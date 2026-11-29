"""Settings model interface."""

from .core import (
    CATEGORY_KEY,
    CATEGORY_ORDER,
    HIDE_FROM_GUI_KEY,
    IS_HOTKEY_KEY,
    LIVE_RELOAD_GROUP_KEY,
    AdvancedOptionsModel,
    AspectFilterType,
    BrowserType,
    CharModel,
    CosmeticFilterType,
    ItemRefreshType,
    LogLevels,
    MoveItemsType,
    SettingsCategory,
    ThemeType,
    UnfilteredUniquesType,
    VisionModeType,
)
from .general import GeneralModel
from .ui import ColorsModel, HSVRangeModel, UiOffsetsModel, UiPosModel, UiRoiModel

type SectionModel = AdvancedOptionsModel | CharModel | GeneralModel
# INI section name -> settings model, in settings GUI order
SECTION_MODELS: dict[str, type[SectionModel]] = {
    "general": GeneralModel,
    "char": CharModel,
    "advanced_options": AdvancedOptionsModel,
}

__all__ = [
    "CATEGORY_KEY",
    "CATEGORY_ORDER",
    "HIDE_FROM_GUI_KEY",
    "IS_HOTKEY_KEY",
    "LIVE_RELOAD_GROUP_KEY",
    "SECTION_MODELS",
    "AdvancedOptionsModel",
    "AspectFilterType",
    "BrowserType",
    "CharModel",
    "ColorsModel",
    "CosmeticFilterType",
    "GeneralModel",
    "HSVRangeModel",
    "ItemRefreshType",
    "LogLevels",
    "MoveItemsType",
    "SectionModel",
    "SettingsCategory",
    "ThemeType",
    "UiOffsetsModel",
    "UiPosModel",
    "UiRoiModel",
    "UnfilteredUniquesType",
    "VisionModeType",
]
