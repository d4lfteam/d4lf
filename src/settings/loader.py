import configparser
import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, cast

from src.settings.constants import BASE_DIR, PARAMS_INI
from src.settings.models import SECTION_MODELS, AdvancedOptionsModel, CharModel, GeneralModel, SectionModel
from src.settings.reload_groups import MANUAL_RESTART_SETTING_KEYS
from src.singleton import singleton

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.settings.types import SettingValue

type StateSnapshot = dict[str, SettingValue]
LOGGER = logging.getLogger(__name__)


class SettingsLoadError(RuntimeError):
    def __init__(self, config_path: Path, error: Exception) -> None:
        self.config_path = config_path
        self.log_path = BASE_DIR / "logs"
        self.original = error
        super().__init__(f"Unable to load settings from {config_path}: {error}")


type ConfigChangeListener = Callable[[frozenset[str]], None]
type ConfigLoadErrorListener = Callable[[SettingsLoadError], None]


def _ini_value(value: SettingValue) -> str:
    return ",".join(map(str, value)) if isinstance(value, list) else str(value)


def _format_value_for_log(value: SettingValue) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value)


class _IniConfigLoader:
    def __init__(self) -> None:
        self._models: dict[str, SectionModel] = {}
        self._parser = configparser.ConfigParser()
        self.user_dir = Path.home() / ".d4lf"
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._change_listeners: list[ConfigChangeListener] = []
        self._load_error_listeners: list[ConfigLoadErrorListener] = []
        self._last_config_signature: tuple[int, int] | None = None
        self._state_snapshot: StateSnapshot = {}
        self.load(notify=False)

    def _config_path(self) -> Path:
        return self.user_dir / PARAMS_INI

    def _get_config_signature(self) -> tuple[int, int] | None:
        try:
            stat_result = self._config_path().stat()
        except OSError:
            return None
        return stat_result.st_mtime_ns, stat_result.st_size

    def _update_snapshot(self) -> set[str]:
        self._last_config_signature = self._get_config_signature()
        previous = self._state_snapshot
        self._state_snapshot = {
            f"{section_name}.{key}": value
            for section_name, model in self._models.items()
            for key, value in model.model_dump(mode="python").items()
        }
        return {key for key, value in self._state_snapshot.items() if previous.get(key) != value}

    def _write_parser(self) -> None:
        with self._config_path().open("w", encoding="utf-8") as config_file:
            self._parser.write(config_file)

    def _publish_changes(self, changed_keys: set[str]) -> None:
        if not changed_keys:
            return
        entries = [f"{key}={_format_value_for_log(self._state_snapshot.get(key))}" for key in sorted(changed_keys)]
        LOGGER.debug("Applied setting %s: %s", "change" if len(entries) == 1 else "changes", ", ".join(entries))
        if changed_keys & MANUAL_RESTART_SETTING_KEYS:
            LOGGER.warning("Please restart d4lf manually to apply vision mode changes.")
        for listener in list(self._change_listeners):
            listener(frozenset(changed_keys))

    def register_change_listener(self, listener: ConfigChangeListener) -> None:
        with self._lock:
            self._change_listeners.append(listener)

    def register_load_error_listener(self, listener: ConfigLoadErrorListener) -> None:
        with self._lock:
            self._load_error_listeners.append(listener)

    def unregister_change_listener(self, listener: ConfigChangeListener) -> None:
        with self._lock:
            self._change_listeners = [existing for existing in self._change_listeners if existing != listener]

    def load(self, clear: bool = False, notify: bool = True) -> None:
        with self._lock:
            config_path = self._config_path()
            if not config_path.exists() or clear:
                config_path.write_text("", encoding="utf-8")
            try:
                parser = configparser.ConfigParser()
                with config_path.open(encoding="utf-8") as config_file:
                    parser.read_file(config_file)
                models = {
                    section: model(
                        # Unknown keys can hold text that ConfigParser fails to interpolate.
                        **{key: parser[section][key] for key in model.model_fields if parser.has_option(section, key)}
                    )
                    for section, model in SECTION_MODELS.items()
                }
            except (OSError, ValueError, configparser.Error) as error:
                wrapped = SettingsLoadError(config_path, error)
                LOGGER.error("Failed to load settings from %s", config_path, exc_info=error)
                for listener in list(self._load_error_listeners):
                    listener(wrapped)
                raise wrapped from error
            self._parser = parser
            self._models = models
            changed_keys = self._update_snapshot()
        if notify:
            self._publish_changes(changed_keys)

    def reload_if_changed(self) -> bool:
        with self._lock:
            current_signature = self._get_config_signature()
            if current_signature == self._last_config_signature:
                return False
        LOGGER.debug("Detected external params.ini change. Reloading configuration.")
        try:
            self.load(notify=True)
        except SettingsLoadError:
            with self._lock:
                self._last_config_signature = current_signature
        return True

    @property
    def advanced_options(self) -> AdvancedOptionsModel:
        return cast("AdvancedOptionsModel", self.section_models["advanced_options"])

    @property
    def char(self) -> CharModel:
        return cast("CharModel", self.section_models["char"])

    @property
    def general(self) -> GeneralModel:
        return cast("GeneralModel", self.section_models["general"])

    @property
    def section_models(self) -> dict[str, SectionModel]:
        self.reload_if_changed()
        return self._models

    def reset_field(self, section: str, key: str) -> None:
        field = SECTION_MODELS[section].model_fields[key]
        self.save_value(section, key, cast("SettingValue", field.get_default(call_default_factory=True)))

    def save_value(self, section: str, key: str, value: SettingValue) -> None:
        with self._lock:
            parser = self._parser
            model = self._models[section]
            setattr(model, key, value)
            if not parser.has_section(section):
                parser.add_section(section)
            new_serialized_value = _ini_value(model.model_dump(mode="json", include={key})[key])
            if parser.get(section, key, fallback=None) == new_serialized_value:
                return
            parser.set(section, key, new_serialized_value)
            self._write_parser()
            changed_keys = self._update_snapshot()
        self._publish_changes(changed_keys)


IniConfigLoader = singleton(_IniConfigLoader)
type IniConfigLoaderType = _IniConfigLoader
