import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from src.item import ASPECT_UPGRADES_LABEL
from src.item.filter.rules import LoadedRules
from src.profiles import ProfileDocumentError, ProfileDocumentStore

if TYPE_CHECKING:
    from pathlib import Path

    from src.profiles import (
        DynamicCharmFilterModel,
        DynamicItemFilterModel,
        DynamicSealFilterModel,
        GlobalUniqueModel,
        ParagonPayloadModel,
        ProfileModel,
        SigilFilterModel,
        TributeFilterModel,
    )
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
        self._rules = LoadedRules.empty()
        self._files_loaded = False
        self._profiles: dict[Path, ProfileModel] = {}
        self._last_loaded: float | None = None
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
        return self._files_loaded

    @staticmethod
    def profile_signature(path: Path) -> tuple[int, int] | None:
        try:
            stat_result = path.stat()
        except OSError:
            return None
        return stat_result.st_mtime_ns, stat_result.st_size

    def did_files_change(self) -> bool:
        if self._last_loaded is None:
            return True
        settings = self._settings_provider()
        current_profiles = [p.strip() for p in settings.general.profiles if p.strip()]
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
        names = ", ".join(failure.name for failure in failure_state)
        message = f"Skipped enabled profiles: {names}."
        if not self._rules.has_profile_rules:
            message += " Filtering is running without profile rules."
        report = ProfileLoadReport(skipped=tuple(failure.name for failure in failure_state), message=message)
        LOGGER.warning(message)
        for listener in self._failure_listeners:
            listener(report)

    def load_files(self) -> LoadedRules:
        settings = self._settings_provider()
        profiles = [p.strip() for p in settings.general.profiles if p.strip()]
        self._files_loaded = True
        previous_signatures, self._profile_signatures = self._profile_signatures, {}
        failures: list[ProfileLoadFailure] = []
        missing_names: list[str] = []
        previous, self._profiles = self._profiles, {}
        if not profiles:
            LOGGER.warning(
                "No profiles are currently loaded. Please load a profile via the Importer, Settings, or Edit Profile sections to begin using the tool."
            )
            self._last_loaded = time.time()
            self._last_profile_list = []
            self._missing_recheck_pending = False
            self._rules = LoadedRules.empty()
            self._emit_load_report([])
            return self._rules

        custom_profile_path = settings.user_dir / "profiles"
        profile_store = ProfileDocumentStore(profiles_dir=custom_profile_path, full_dump=False)
        affix_filters: dict[str, list[DynamicItemFilterModel]] = {}
        aspect_upgrade_filters: dict[str, list[str]] = {}
        paragon_filters: dict[str, ParagonPayloadModel] = {}
        global_unique_filters: dict[str, list[GlobalUniqueModel]] = {}
        seal_filters: dict[str, list[DynamicSealFilterModel]] = {}
        charm_filters: dict[str, list[DynamicCharmFilterModel]] = {}
        sigil_filters: dict[str, SigilFilterModel] = {}
        tribute_filters: dict[str, TributeFilterModel] = {}
        for profile_str in profiles:
            custom_file_path = custom_profile_path / f"{profile_str}.yaml"
            signature = self.profile_signature(custom_file_path)
            if signature is None:
                LOGGER.error("Could not load profile %s. Checked: %s", profile_str, custom_file_path)
                failures.append(ProfileLoadFailure(profile_str, "missing", None))
                missing_names.append(profile_str)
                self._missing_profile_checks[profile_str] = self._missing_profile_checks.get(profile_str, 0) + 1
                self._missing_recheck_pending = self._missing_profile_checks[profile_str] < MISSING_PROFILE_CHECK_LIMIT
                continue
            self._profile_signatures[custom_file_path] = signature
            self._missing_profile_checks.pop(profile_str, None)
            try:
                cached = previous.get(custom_file_path)
                if cached is not None and previous_signatures.get(custom_file_path) == signature:
                    data = cached
                else:
                    data = profile_store.load(custom_file_path).profile
                self._profiles[custom_file_path] = data
            except ProfileDocumentError, OSError:
                LOGGER.exception("Failed to load enabled profile %s", profile_str)
                failures.append(ProfileLoadFailure(profile_str, "invalid", signature))
                continue

            info_str = f"Loading profile {profile_str}: "
            sections: list[str] = []
            if data.affixes:
                affix_filters[data.name] = data.affixes
                sections.append("Affixes")
            if data.aspect_upgrades:
                aspect_upgrade_filters[data.name] = data.aspect_upgrades
                sections.append(ASPECT_UPGRADES_LABEL)
            if data.seals:
                seal_filters[data.name] = data.seals
                sections.append("Seals")
            if data.charms:
                charm_filters[data.name] = data.charms
                sections.append("Charms")
            if data.sigils.blacklist or data.sigils.whitelist or data.sigils.rarities:
                sigil_filters[data.name] = data.sigils
                sections.append("Sigils")
            if data.tributes is not None:
                tribute_filters[data.name] = data.tributes
                sections.append("Tributes")
            if data.global_uniques:
                global_unique_filters[data.name] = data.global_uniques
                sections.append("GlobalUniques")
            if data.paragon:
                paragon_filters[custom_file_path.stem] = data.paragon
                sections.append("Paragon")
            LOGGER.info((info_str + " ".join(sections)).rstrip())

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
        self._last_loaded = time.time()
        self._last_profile_list = profiles.copy()
        self._rules = LoadedRules(
            affix_filters=affix_filters,
            aspect_upgrade_filters=aspect_upgrade_filters,
            paragon_filters=paragon_filters,
            global_unique_filters=global_unique_filters,
            seal_filters=seal_filters,
            charm_filters=charm_filters,
            sigil_filters=sigil_filters,
            tribute_filters=tribute_filters,
        )
        self._emit_load_report(failures)
        return self._rules
