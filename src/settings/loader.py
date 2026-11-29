import configparser
import logging
import pathlib
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from src.settings.constants import PARAMS_INI
from src.settings.errors import ConfigLoadErrorListener, SettingsLoadError, log_load_error, make_cleanup_record
from src.settings.models import GeneralModel
from src.settings.models.core import AdvancedOptionsModel, CharModel
from src.singleton import singleton

if TYPE_CHECKING:
    from src.settings.types import SettingValue

type SectionModel = AdvancedOptionsModel | CharModel | GeneralModel
type StateSnapshot = dict[str, SettingValue]
LOGGER = logging.getLogger(__name__)
MANUAL_RESTART_SETTING_KEYS = {"general.vision_mode_type"}
MOVE_ITEM_TYPE_KEYS = ("move_to_inv_item_type", "move_to_stash_item_type")
MIGRATED_MOVE_ITEM_TYPES = "favorites,junk,unmarked"
ConfigChangeListener = Callable[[frozenset[str]], None]


def _section_values(parser: configparser.ConfigParser, section: str) -> dict[str, str]:
    return dict(parser[section]) if section in parser else {}


def _changed_keys(previous_snapshot: StateSnapshot, current_snapshot: StateSnapshot) -> set[str]:
    return {
        key
        for key in previous_snapshot.keys() | current_snapshot.keys()
        if previous_snapshot.get(key) != current_snapshot.get(key)
    }


def _format_value_for_log(value: SettingValue) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value)


def _notify_all[T](listeners: list[Callable[[T], None]], value: T, failure_message: str) -> None:
    for listener in list(listeners):
        try:
            listener(value)
        except Exception:
            LOGGER.exception(failure_message)


class _IniConfigLoader:
    def __init__(self) -> None:
        self._advanced_options = AdvancedOptionsModel()
        self._char = CharModel()
        self._general = GeneralModel()
        self._parser: configparser.ConfigParser | None = None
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

    def _section_models(self) -> dict[str, SectionModel]:
        return {"advanced_options": self._advanced_options, "char": self._char, "general": self._general}

    def _capture_state_snapshot(self) -> StateSnapshot:
        return {
            f"{section_name}.{key}": value
            for section_name, model in self._section_models().items()
            for key, value in model.model_dump(mode="python").items()
        }

    def _write_parser(self) -> None:
        if self._parser is None:
            msg = "Config parser has not been initialized"
            raise RuntimeError(msg)
        with self._config_path().open("w", encoding="utf-8") as config_file:
            self._parser.write(config_file)

    def _remove_defunct_entries(self, parser: configparser.ConfigParser) -> bool:
        cleaned = False
        for section, model in self._section_models().items():
            if section not in parser:
                continue
            for key in list(parser[section]):
                if key in type(model).model_fields:
                    continue
                self._log_cleanup("Deprecated key=%s found in [%s]. Removing it from %s.", (key, section, PARAMS_INI))
                parser.remove_option(section, key)
                cleaned = True
        for key in MOVE_ITEM_TYPE_KEYS:
            value = parser.get("general", key, fallback="")
            if "everything" in value.lower():
                self._log_cleanup(
                    "Deprecated value=%s found in [%s] %s. Migrating it to %s in %s.",
                    (value, "general", key, MIGRATED_MOVE_ITEM_TYPES, PARAMS_INI),
                )
                parser.set("general", key, MIGRATED_MOVE_ITEM_TYPES)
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
        _notify_all(self._change_listeners, frozenset(changed_keys), "Failed to notify config listener")

    def register_change_listener(self, listener: ConfigChangeListener) -> None:
        with self._lock:
            if listener not in self._change_listeners:
                self._change_listeners.append(listener)

    def register_load_error_listener(self, listener: ConfigLoadErrorListener) -> None:
        with self._lock:
            if listener not in self._load_error_listeners:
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
                advanced_options = AdvancedOptionsModel(**_section_values(parser, "advanced_options"))
                char = CharModel(**_section_values(parser, "char"))
                general = GeneralModel(**_section_values(parser, "general"))
            except Exception as error:
                wrapped = SettingsLoadError(config_path, error)
                log_load_error(wrapped)
                _notify_all(self._load_error_listeners, wrapped, "Failed to notify settings load error listener")
                raise wrapped from error
            self._parser = parser
            self._advanced_options = advanced_options
            self._char = char
            self._general = general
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
        return self._advanced_options

    @property
    def char(self) -> CharModel:
        self.reload_if_changed()
        return self._char

    @property
    def general(self) -> GeneralModel:
        self.reload_if_changed()
        return self._general

    @property
    def user_dir(self) -> Path:
        return self._user_dir

    def save_value(self, section: str, key: str, value: SettingValue) -> None:
        with self._lock:
            if self._parser is None:
                self.load(notify=False)
            parser = self._parser
            if parser is None:
                msg = "Config parser could not be initialized"
                raise RuntimeError(msg)
            previous_snapshot = self._state_snapshot.copy()
            if (model := self._section_models().get(section)) is not None:
                setattr(model, key, value)
            if section not in parser.sections():
                parser.add_section(section)
            new_serialized_value = str(value)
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
