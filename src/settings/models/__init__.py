from .core import IS_HOTKEY_KEY, LIVE_RELOAD_GROUP_KEY, AdvancedOptionsModel, CharModel
from .general import GeneralModel

type SectionModel = AdvancedOptionsModel | CharModel | GeneralModel
# INI section name -> settings model, in settings GUI order
SECTION_MODELS: dict[str, type[SectionModel]] = {
    "general": GeneralModel,
    "char": CharModel,
    "advanced_options": AdvancedOptionsModel,
}

__all__ = [
    "IS_HOTKEY_KEY",
    "LIVE_RELOAD_GROUP_KEY",
    "SECTION_MODELS",
    "AdvancedOptionsModel",
    "CharModel",
    "GeneralModel",
    "SectionModel",
]
