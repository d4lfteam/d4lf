import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from src.item import ASPECT_UPGRADES_LABEL
from src.item.filter.rules import LoadedRules
from src.profiles import ProfileDocumentError, ProfileDocumentStore

if TYPE_CHECKING:
    from pathlib import Path

    from src.profiles import ProfileModel
    from src.settings import IniConfigLoaderType

LOGGER = logging.getLogger(__name__)
MISSING_PROFILE_CHECK_LIMIT = 2


@dataclass(frozen=True)
class ProfileLoadReport:
    skipped: tuple[str, ...]
    message: str


ProfileLoadListener = Callable[[ProfileLoadReport], None]


@dataclass(frozen=True)
class ProfileLoadFailure:
    name: str
    reason: Literal["missing", "invalid"]
    signature: tuple[int, int] | None


class ProfileRulesRepository:
    def __init__(self, settings_provider: Callable[[], IniConfigLoaderType]) -> None:
        self._settings_provider = settings_provider
        self._rules = LoadedRules()
        self._profiles: dict[Path, ProfileModel] = {}
        self._last_profile_list: list[str] | None = None
        self._profile_signatures: dict[Path, tuple[int, int]] = {}
        self._missing_profile_checks: dict[str, int] = {}
        self._missing_recheck_pending = False
        self._failure_state: tuple[ProfileLoadFailure, ...] = ()
        self._failure_listeners: list[ProfileLoadListener] = []

    @property
    def rules(self) -> LoadedRules:
        return self._rules

    @property
    def files_loaded(self) -> bool:
        return self._last_profile_list is not None

    @staticmethod
    def profile_signature(path: Path) -> tuple[int, int] | None:
        try:
            stat_result = path.stat()
        except OSError:
            return None
        return stat_result.st_mtime_ns, stat_result.st_size

    def did_files_change(self) -> bool:
        if not self.files_loaded:
            return True
        settings = self._settings_provider()
        current_profiles = settings.general.profiles
        if self._last_profile_list != current_profiles:
            LOGGER.info(f"Profile list changed: {self._last_profile_list} → {current_profiles}")
            return True

        if self._missing_recheck_pending:
            self._missing_recheck_pending = False
            return True
        profiles_dir = settings.user_dir / "profiles"
        return any(
            self.profile_signature(path) != self._profile_signatures.get(path)
            for path in (profiles_dir / f"{name}.yaml" for name in current_profiles)
        )

    def register_profile_failure_listener(self, listener: ProfileLoadListener) -> None:
        if listener not in self._failure_listeners:
            self._failure_listeners.append(listener)

    def _emit_load_report(self, failures: list[ProfileLoadFailure]) -> None:
        failure_state = tuple(
            sorted(failures, key=lambda failure: (failure.name, failure.reason, failure.signature or ()))
        )
        if not failure_state or failure_state == self._failure_state:
            self._failure_state = failure_state
            return
        self._failure_state = failure_state
        names = tuple(failure.name for failure in failure_state)
        message = f"Skipped enabled profiles: {', '.join(names)}."
        if not self._rules.has_profile_rules:
            message += " Filtering is running without profile rules."
        report = ProfileLoadReport(skipped=names, message=message)
        LOGGER.warning(message)
        for listener in self._failure_listeners:
            listener(report)

    def load_files(self) -> LoadedRules:
        settings = self._settings_provider()
        profiles = settings.general.profiles.copy()
        previous_signatures, self._profile_signatures = self._profile_signatures, {}
        failures: list[ProfileLoadFailure] = []
        missing_names: list[str] = []
        previous, self._profiles = self._profiles, {}
        if not profiles:
            LOGGER.warning(
                "No profiles are currently loaded. Please load a profile via the Importer, Settings, or Edit Profile sections to begin using the tool."
            )
            self._missing_recheck_pending = False

        rules = LoadedRules()
        profiles_dir = settings.user_dir / "profiles"
        profile_store = ProfileDocumentStore(profiles_dir=profiles_dir, full_dump=False)
        for name in profiles:
            path = profiles_dir / f"{name}.yaml"
            signature = self.profile_signature(path)
            if signature is None:
                LOGGER.error("Could not load profile %s. Checked: %s", name, path)
                failures.append(ProfileLoadFailure(name, "missing", None))
                missing_names.append(name)
                self._missing_profile_checks[name] = self._missing_profile_checks.get(name, 0) + 1
                self._missing_recheck_pending = self._missing_profile_checks[name] < MISSING_PROFILE_CHECK_LIMIT
                continue
            self._profile_signatures[path] = signature
            self._missing_profile_checks.pop(name, None)
            try:
                cached = previous.get(path)
                if cached is not None and previous_signatures.get(path) == signature:
                    data = cached
                else:
                    data = profile_store.load(path).profile
                self._profiles[path] = data
            except ProfileDocumentError, OSError:
                LOGGER.exception("Failed to load enabled profile %s", name)
                failures.append(ProfileLoadFailure(name, "invalid", signature))
                continue

            sections: list[str] = []
            if data.affixes:
                rules.affix_filters[data.name] = data.affixes
                sections.append("Affixes")
            if data.aspect_upgrades:
                rules.aspect_upgrade_filters[data.name] = data.aspect_upgrades
                sections.append(ASPECT_UPGRADES_LABEL)
            if data.seals:
                rules.seal_filters[data.name] = data.seals
                sections.append("Seals")
            if data.charms:
                rules.charm_filters[data.name] = data.charms
                sections.append("Charms")
            if data.sigils.blacklist or data.sigils.whitelist or data.sigils.rarities:
                rules.sigil_filters[data.name] = data.sigils
                sections.append("Sigils")
            if data.tributes is not None:
                rules.tribute_filters[data.name] = data.tributes
                sections.append("Tributes")
            if data.global_uniques:
                rules.global_unique_filters[data.name] = data.global_uniques
                sections.append("GlobalUniques")
            if data.paragon:
                rules.paragon_filters[path.stem] = data.paragon
                sections.append("Paragon")
            LOGGER.info(f"Loading profile {name}: {' '.join(sections)}".rstrip())

        if missing_names:
            still_missing = [
                name
                for name in missing_names
                if self._missing_profile_checks.get(name, 0) >= MISSING_PROFILE_CHECK_LIMIT
            ]
            if still_missing:
                remaining = [name for name in profiles if name not in still_missing]
                settings.save_value("general", "profiles", ",".join(remaining))
                self._missing_recheck_pending = False
                profiles = remaining
        self._last_profile_list = profiles
        self._rules = rules
        self._emit_load_report(failures)
        return self._rules
