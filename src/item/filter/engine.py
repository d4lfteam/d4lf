import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.rules import LoadedRules
from src.profiles import ProfileDocumentError, ProfileDocumentStore
from src.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from src.item.models import FilterResult, Item
    from src.profiles import ParagonPayloadModel, ProfileModel

LOGGER = logging.getLogger(__name__)
MISSING_PROFILE_CHECK_LIMIT = 2

type FileSignature = tuple[int, int]


@dataclass(frozen=True)
class ProfileLoadReport:
    skipped: tuple[str, ...]
    message: str


ProfileLoadListener = Callable[[ProfileLoadReport], None]


def _file_signature(path: Path) -> FileSignature | None:
    try:
        stat_result = path.stat()
    except OSError:
        return None
    return stat_result.st_mtime_ns, stat_result.st_size


class FilterEngine(FilterEvaluator):
    def __init__(self) -> None:
        super().__init__(LoadedRules())
        self._last_profile_list: list[str] | None = None
        self._signatures: dict[Path, FileSignature] = {}
        self._profiles: dict[Path, ProfileModel] = {}
        self._missing_checks: dict[str, int] = {}
        self._missing_recheck_pending = False
        self._failures: list[tuple[str, FileSignature | None]] = []
        self._failure_listeners: list[ProfileLoadListener] = []

    def register_profile_failure_listener(self, listener: ProfileLoadListener) -> None:
        self._failure_listeners.append(listener)

    def did_files_change(self) -> bool:
        if self._last_profile_list is None:
            return True
        settings = get_settings()
        current_profiles = settings.general.profiles
        if self._last_profile_list != current_profiles:
            LOGGER.info(f"Profile list changed: {self._last_profile_list} → {current_profiles}")
            return True
        if self._missing_recheck_pending:
            self._missing_recheck_pending = False
            return True
        profiles_dir = settings.user_dir / "profiles"
        return any(
            _file_signature(path) != self._signatures.get(path)
            for path in (profiles_dir / f"{name}.yaml" for name in current_profiles)
        )

    def _refresh_rules(self) -> None:
        if self.did_files_change():
            self.load_files()

    def get_paragon_filters(self) -> Mapping[str, ParagonPayloadModel]:
        self._refresh_rules()
        return self.rules.paragon_filters

    def for_scan(self) -> FilterEvaluator:
        self._refresh_rules()
        # Settings are edited in place, so a scan needs its own copy to stay consistent.
        return FilterEvaluator(self.rules, get_settings().general.model_copy())

    @override
    def should_keep(self, item: Item) -> FilterResult:
        self._refresh_rules()
        self.evaluation_settings = get_settings().general
        return super().should_keep(item)

    def _report_failures(self, failures: list[tuple[str, FileSignature | None]]) -> None:
        failures.sort(key=lambda failure: failure[0])
        if failures == self._failures:
            return
        self._failures = failures
        if not failures:
            return
        names = tuple(name for name, _ in failures)
        message = f"Skipped enabled profiles: {', '.join(names)}."
        if not self.rules.has_profile_rules:
            message += " Filtering is running without profile rules."
        LOGGER.warning(message)
        for listener in self._failure_listeners:
            listener(ProfileLoadReport(skipped=names, message=message))

    def load_files(self) -> None:
        settings = get_settings()
        profiles = settings.general.profiles.copy()
        if not profiles:
            LOGGER.warning(
                "No profiles are currently loaded. Please load a profile via the Importer, Settings, or Edit Profile sections to begin using the tool."
            )

        rules = LoadedRules()
        loaded: dict[Path, ProfileModel] = {}
        signatures: dict[Path, FileSignature] = {}
        failures: list[tuple[str, FileSignature | None]] = []
        dropped: list[str] = []
        store = ProfileDocumentStore(profiles_dir=settings.user_dir / "profiles", full_dump=False)
        for name in profiles:
            path = store.profiles_dir / f"{name}.yaml"
            signature = _file_signature(path)
            if signature is None:
                LOGGER.error("Could not load profile %s. Checked: %s", name, path)
                failures.append((name, None))
                self._missing_checks[name] = self._missing_checks.get(name, 0) + 1
                if self._missing_checks[name] >= MISSING_PROFILE_CHECK_LIMIT:
                    dropped.append(name)
                continue
            signatures[path] = signature
            self._missing_checks.pop(name, None)
            try:
                cached = self._profiles.get(path) if self._signatures.get(path) == signature else None
                loaded[path] = store.load(path).profile if cached is None else cached
            except ProfileDocumentError, OSError:
                LOGGER.exception("Failed to load enabled profile %s", name)
                failures.append((name, signature))
                continue
            sections = rules.add_profile(loaded[path], paragon_name=path.stem)
            LOGGER.info(f"Loading profile {name}: {' '.join(sections)}".rstrip())

        self._missing_recheck_pending = not dropped and any(signature is None for _, signature in failures)
        if dropped:
            profiles = [name for name in profiles if name not in dropped]
            settings.save_value("general", "profiles", ",".join(profiles))
        self._last_profile_list = profiles
        self._profiles = loaded
        self._signatures = signatures
        self._rules = rules
        self._report_failures(failures)
