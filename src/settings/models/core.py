import enum
import logging
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, NonNegativeInt, field_validator, model_validator
lazy from pydantic.config import JsonDict

from src.settings.binding import canonicalize_hotkey
from src.settings.types import SettingInput  # ruff:ignore[TC001]

MODULE_LOGGER = logging.getLogger(__name__)
HIDE_FROM_GUI_KEY = "hide_from_gui"
IS_HOTKEY_KEY = "is_hotkey"
CATEGORY_KEY = "category"


class SettingsCategory(enum.StrEnum):
    PROFILES = "📄 Profiles"
    LOOT = "📦 Loot Behavior"
    AUTOMATION = "🤖 Automation"
    STASH = "🎒 Stash & Transfer"
    UI = "🎨 UI & Theme"
    SYSTEM = "⚙️ System & Paths"
    HOTKEYS = "⌨️ Hotkeys"
    ADVANCED = "🛠️ Advanced"


LIVE_RELOAD_GROUP_KEY = "live_reload_group"


class AspectFilterType(enum.StrEnum):
    all = enum.auto()
    none = enum.auto()
    upgrade = enum.auto()


class BrowserType(enum.StrEnum):
    edge = enum.auto()
    chrome = enum.auto()
    firefox = enum.auto()


class CosmeticFilterType(enum.StrEnum):
    junk = enum.auto()
    ignore = enum.auto()


class ItemRefreshType(enum.StrEnum):
    force_with_filter = enum.auto()
    force_without_filter = enum.auto()
    no_refresh = enum.auto()


class LogLevels(enum.StrEnum):
    debug = enum.auto()
    info = enum.auto()
    warning = enum.auto()
    error = enum.auto()
    critical = enum.auto()


class MoveItemsType(enum.StrEnum):
    favorites = enum.auto()
    junk = enum.auto()
    unmarked = enum.auto()


class ThemeType(enum.StrEnum):
    dark = enum.auto()
    light = enum.auto()


class UnfilteredUniquesType(enum.StrEnum):
    favorite = enum.auto()
    ignore = enum.auto()
    junk = enum.auto()


class VisionModeType(enum.StrEnum):
    highlight_matches = enum.auto()
    fast = enum.auto()


class _IniBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, validate_assignment=True)


def _setting[T](
    category: SettingsCategory, title: str | None, description: str, *, default: T, reload_group: str | None = None
) -> T:
    metadata: JsonDict = {CATEGORY_KEY: category}
    if reload_group is not None:
        metadata[LIVE_RELOAD_GROUP_KEY] = reload_group
    return Field(default=default, title=title, description=description, json_schema_extra=metadata)


Hotkey = Annotated[str, AfterValidator(canonicalize_hotkey)]


def _hotkey(default: str, description: str, title: str | None = None) -> str:
    return Field(
        default=default,
        title=title,
        description=description,
        json_schema_extra={IS_HOTKEY_KEY: "True", CATEGORY_KEY: SettingsCategory.HOTKEYS},
    )


class AdvancedOptionsModel(_IniBaseModel):
    disable_tts_warning: bool = _setting(
        SettingsCategory.ADVANCED,
        "Disable TTS Warning",
        "If TTS is working for you but you are still receiving the warning, check this box to disable it.",
        default=False,
    )
    exit_key: Hotkey = _hotkey("f12", "Hotkey to exit d4lf")
    fast_vision_mode_coordinates: tuple[NonNegativeInt, NonNegativeInt] | None = _setting(
        SettingsCategory.ADVANCED,
        "Fast Vision Mode Coordinates",
        "The top left coordinates of the desired location of the fast vision mode overlay in pixels. For example: (300, 500). Set to blank for default behavior.",
        default=None,
    )
    force_refresh_only: Hotkey = _hotkey(
        "ctrl+shift+f11",
        "Hotkey to refresh the junk/favorite status of all items in your inventory/stash. A filter is not run after.",
    )
    info_overlay: Hotkey = _hotkey("f6", "Hotkey to open/close the info panel overlay")
    log_lvl: LogLevels = _setting(
        SettingsCategory.ADVANCED,
        "Logging Detail Level",
        "The level at which logs are written",
        default=LogLevels.info,
        reload_group="log_level",
    )
    log_timestamp: bool = _setting(
        SettingsCategory.ADVANCED,
        "Show Timestamps In Logs",
        "Include timestamps in Dashboard and Full Logs messages. Log files always include timestamps.",
        default=False,
        reload_group="log_level",
    )
    technical_log_info: bool = _setting(
        SettingsCategory.ADVANCED,
        "Show Technical Information In Logs",
        "Include technical information (thread, level, logger name, line number) in Dashboard and Full Logs "
        "messages. Log files always include this information.",
        default=False,
        reload_group="log_level",
    )
    max_missing_affixes_shown: NonNegativeInt = _setting(
        SettingsCategory.ADVANCED,
        "Max Missing Affixes Shown",
        "How many missing filter affixes the vision mode overlays show per matched profile, in the order they "
        "appear in the profile. 0 hides them.",
        default=0,
    )
    move_to_chest: Hotkey = _hotkey("f8", "Hotkey to move configured items from inventory to stash")
    move_to_inv: Hotkey = _hotkey("f7", "Hotkey to move configured items from stash to inventory")
    process_name: str = _setting(
        SettingsCategory.ADVANCED,
        "Diablo IV Process Name",
        "The process that is running Diablo 4. You should never need to change this.",
        default="Diablo IV.exe",
    )
    run_filter: Hotkey = _hotkey(
        "f11", "Hotkey to run the filter process. If the item matches no profiles, it is marked as junk."
    )
    run_filter_drop: Hotkey = _hotkey(
        "ctrl+f11", "Hotkey to run the filter process. If the item matches no profiles, it is dropped."
    )
    run_filter_force_refresh: Hotkey = _hotkey(
        "shift+f11",
        "Hotkey to run the filter process with a force refresh. The status of all junk/favorite items will be reset",
    )
    run_vision_mode: Hotkey = _hotkey("f9", "Hotkey to enable/disable the vision mode")
    toggle_paragon_overlay: Hotkey = _hotkey("f10", "Hotkey to open/close the Paragon overlay")
    vision_mode_only: bool = _setting(
        SettingsCategory.AUTOMATION,
        "Vision Mode Only",
        "Only allow vision mode to run. All hotkeys and actions that click will be disabled.",
        default=False,
        reload_group="hotkeys",
    )

    @model_validator(mode="after")
    def key_must_be_unique(self) -> AdvancedOptionsModel:
        keys = [
            getattr(self, name)
            for name, field in type(self).model_fields.items()
            if isinstance(field.json_schema_extra, dict) and IS_HOTKEY_KEY in field.json_schema_extra
        ]
        if len(set(keys)) != len(keys):
            msg = "hotkeys must be unique"
            raise ValueError(msg)
        return self

    @field_validator("fast_vision_mode_coordinates", mode="before")
    @classmethod
    def parse_fast_vision_mode_coordinates(cls, v: SettingInput) -> SettingInput:
        if not isinstance(v, str):
            return v
        return None if v == "None" else v.strip("()").replace(",", " ").split() or None


class CharModel(_IniBaseModel):
    inventory: Hotkey = _hotkey("i", "Hotkey in Diablo IV to open inventory", "Inventory Hotkey")
