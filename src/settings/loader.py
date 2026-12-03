import configparser
import logging
import pathlib
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

from src.settings.constants import PARAMS_INI
from src.settings.errors import ConfigLoadErrorListener, SettingsLoadError, log_load_error, make_cleanup_record
from src.settings.models import SECTION_MODELS, AdvancedOptionsModel, CharModel, GeneralModel, SectionModel
from src.singleton import singleton

if TYPE_CHECKING:
    from src.settings.types import SettingValue

type StateSnapshot = dict[str, SettingValue]
LOGGER = logging.getLogger(__name__)
MANUAL_RESTART_SETTING_KEYS = {"general.vision_mode_type"}
ConfigChangeListener = Callable[[frozenset[str]], None]


def _section_values(parser: configparser.ConfigParser, section: str) -> dict[str, str]:
    return dict(parser[section]) if section in parser else {}


def _changed_keys(previous_snapshot: StateSnapshot, current_snapshot: StateSnapshot) -> set[str]:
    return {
        key
        for key in previous_snapshot.keys() | current_snapshot.keys()
        if previous_snapshot.get(key) != current_snapshot.get(key)
    }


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
        self._user_dir = pathlib.Path.home() / ".d4lf"
        self._user_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._change_listeners: list[ConfigChangeListener] = []
        self._load_error_listeners: list[ConfigLoadErrorListener] = []
        self._last_config_signature: tuple[int, int] | None = None
        self._state_snapshot: StateSnapshot = {}
        self._deferred_cleanup_log_records: list[logging.LogRecord] = []
        self._defer_cleanup_log_records = True
        self.load(notify=False)

    def _config_path(self) -> Path:
        return self.user_dir / PARAMS_INI

    def _get_config_signature(self) -> tuple[int, int] | None:
        path = self._config_path()
        if not path.exists():
            return None
        stat_result = path.stat()
        return stat_result.st_mtime_ns, stat_result.st_size

    def _capture_state_snapshot(self) -> StateSnapshot:
        return {
            f"{section_name}.{key}": value
            for section_name, model in self._models.items()
            for key, value in model.model_dump(mode="python").items()
        }

    def _write_parser(self) -> None:
        with self._config_path().open("w", encoding="utf-8") as config_file:
            self._parser.write(config_file)

    def _remove_defunct_entries(self, parser: configparser.ConfigParser) -> bool:
        cleaned = False
        for section, model in SECTION_MODELS.items():
            if section not in parser:
                continue
            for key in list(parser[section]):
                if key in model.model_fields:
                    continue
                self._log_cleanup("Deprecated key=%s found in [%s]. Removing it from %s.", (key, section, PARAMS_INI))
                parser.remove_option(section, key)
                cleaned = True
        return cleaned

    def _log_cleanup(self, message: str, args: tuple[SettingValue, ...]) -> None:
        record = make_cleanup_record(LOGGER, message, args)
        if self._defer_cleanup_log_records:
            self._deferred_cleanup_log_records.append(record)
        if LOGGER.isEnabledFor(logging.WARNING):
            LOGGER.handle(record)

    def consume_deferred_cleanup_log_records(self) -> list[logging.LogRecord]:
        with self._lock:
            records = self._deferred_cleanup_log_records.copy()
            self._deferred_cleanup_log_records.clear()
            self._defer_cleanup_log_records = False
            return records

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
            previous_snapshot = self._state_snapshot.copy()
            config_path = self._config_path()
            if not config_path.exists() or clear:
                config_path.write_text("", encoding="utf-8")
            try:
                parser = configparser.ConfigParser()
                with config_path.open(encoding="utf-8") as config_file:
                    parser.read_file(config_file)
                cleanup_needed = self._remove_defunct_entries(parser)
                models = {
                    section: model(**_section_values(parser, section)) for section, model in SECTION_MODELS.items()
                }
            except (OSError, ValueError, configparser.Error) as error:
                wrapped = SettingsLoadError(config_path, error)
                log_load_error(wrapped)
                for listener in list(self._load_error_listeners):
                    listener(wrapped)
                raise wrapped from error
            self._parser = parser
            self._models = models
            if cleanup_needed:
                self._write_parser()
            self._last_config_signature = self._get_config_signature()
            self._state_snapshot = self._capture_state_snapshot()
            changed_keys = _changed_keys(previous_snapshot, self._state_snapshot)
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
        self.reload_if_changed()
        return cast("AdvancedOptionsModel", self._models["advanced_options"])

    @property
    def char(self) -> CharModel:
        self.reload_if_changed()
        return cast("CharModel", self._models["char"])

    @property
    def general(self) -> GeneralModel:
        self.reload_if_changed()
        return cast("GeneralModel", self._models["general"])

    @property
    def section_models(self) -> dict[str, SectionModel]:
        self.reload_if_changed()
        return self._models

    @property
    def user_dir(self) -> Path:
        return self._user_dir

    def save_value(self, section: str, key: str, value: SettingValue) -> None:
        with self._lock:
            parser = self._parser
            previous_snapshot = self._state_snapshot.copy()
            model = self._models[section]
            setattr(model, key, value)
            if not parser.has_section(section):
                parser.add_section(section)
            new_serialized_value = _ini_value(model.model_dump(mode="json", include={key})[key])
            if parser.get(section, key, fallback=None) == new_serialized_value:
                return
            parser.set(section, key, new_serialized_value)
            self._write_parser()
            self._last_config_signature = self._get_config_signature()
            self._state_snapshot = self._capture_state_snapshot()
            changed_keys = _changed_keys(previous_snapshot, self._state_snapshot)
        self._publish_changes(changed_keys)


IniConfigLoader = singleton(_IniConfigLoader)
type IniConfigLoaderType = _IniConfigLoader
