from src.settings.binding import canonicalize_hotkey, normalize_hotkey
from src.settings.constants import BASE_DIR, PARAMS_INI
from src.settings.errors import SettingsLoadError
from src.settings.loader import IniConfigLoader, IniConfigLoaderType
from src.settings.models import GeneralModel
from src.settings.models.core import (
    CATEGORY_KEY,
    CATEGORY_ORDER,
    HIDE_FROM_GUI_KEY,
    IS_HOTKEY_KEY,
    AdvancedOptionsModel,
    AspectFilterType,
    BrowserType,
    CosmeticFilterType,
    ItemRefreshType,
    LogLevels,
    MoveItemsType,
    SettingsCategory,
    UnfilteredUniquesType,
    VisionModeType,
)
from src.settings.reload_groups import HOTKEY_SETTING_KEYS, LANGUAGE_SETTING_KEYS, LOG_LEVEL_SETTING_KEYS
from src.settings.scaling import ResManager, ResManagerType
from src.settings.types import Template
from src.settings.validation import check_greater_than_zero


def get_settings() -> IniConfigLoaderType:
    return IniConfigLoader()


def get_ui_coordinates() -> ResManagerType:
    return ResManager()


__all__ = [
    "BASE_DIR",
    "CATEGORY_KEY",
    "CATEGORY_ORDER",
    "HIDE_FROM_GUI_KEY",
    "HOTKEY_SETTING_KEYS",
    "IS_HOTKEY_KEY",
    "LANGUAGE_SETTING_KEYS",
    "LOG_LEVEL_SETTING_KEYS",
    "PARAMS_INI",
    "AdvancedOptionsModel",
    "AspectFilterType",
    "BrowserType",
    "CosmeticFilterType",
    "GeneralModel",
    "IniConfigLoaderType",
    "ItemRefreshType",
    "LogLevels",
    "MoveItemsType",
    "SettingsCategory",
    "SettingsLoadError",
    "Template",
    "UnfilteredUniquesType",
    "VisionModeType",
    "canonicalize_hotkey",
    "check_greater_than_zero",
    "get_settings",
    "get_ui_coordinates",
    "normalize_hotkey",
]
