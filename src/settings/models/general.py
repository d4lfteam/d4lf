from pydantic import Field, field_serializer, field_validator, model_validator

from src.settings.models.core import (
    CATEGORY_KEY,
    HIDE_FROM_GUI_KEY,
    LIVE_RELOAD_GROUP_KEY,
    MODULE_LOGGER,
    AspectFilterType,
    BrowserType,
    CosmeticFilterType,
    MoveItemsType,
    SettingsCategory,
    ThemeType,
    UnfilteredUniquesType,
    VisionModeType,
    _IniBaseModel,
    _setting,
)
from src.settings.types import SettingInput  # ruff:ignore[TC001]

FILTER_OVERRIDE_DESCRIPTION = (
    "When disabled, all {category} are skipped, including Mythic items. When enabled, Mythic items are always kept."
)

VALID_MAX_STASH_TABS_MIN = 6
VALID_MAX_STASH_TABS_MAX = 7
OVERLAY_FONT_SIZE_MIN = 10
OVERLAY_FONT_SIZE_MAX = 20


def _filter_override(category: str) -> bool:
    return _setting(
        SettingsCategory.LOOT,
        f"Filter {category.title()}",
        FILTER_OVERRIDE_DESCRIPTION.format(category=category),
        default=True,
    )


def _transfer_types(title: str) -> list[MoveItemsType]:
    return _setting(
        SettingsCategory.STASH,
        title,
        "When doing stash/inventory transfer, what types of items should be moved",
        default=list(MoveItemsType),
    )


class GeneralModel(_IniBaseModel):
    auto_use_temper_manuals: bool = _setting(
        SettingsCategory.AUTOMATION,
        "Auto-use Temper Manuals",
        "When using the loot filter, should found temper manuals be automatically used? Note: Will not work with stash open.",
        default=True,
    )
    browser: BrowserType = _setting(
        SettingsCategory.SYSTEM,
        "Browser",
        "Which browser to use to get builds. InfinityBuilds always requires Google Chrome. "
        "D4Guides requires Google Chrome only when Import Seals or Import Charms is enabled.",
        default=BrowserType.chrome,
    )
    check_chest_tabs: list[int] = _setting(
        SettingsCategory.STASH,
        "Stash Tabs to Filter",
        "Which stash tabs to check. Note: All tabs available (6 or 7) must be unlocked!",
        default=[0, 1],
    )
    do_not_junk_ancestral_legendaries: bool = _setting(
        SettingsCategory.LOOT, "Protective Ancestral Filter", "Do not mark ancestral legendaries as junk", default=False
    )
    filter_equipment: bool = _filter_override("equipment")
    filter_sigils: bool = _filter_override("sigils")
    filter_tributes: bool = _filter_override("tributes")
    filter_seals: bool = _filter_override("seals")
    filter_charms: bool = _filter_override("charms")
    full_dump: bool = _setting(
        SettingsCategory.ADVANCED,
        None,
        "When using the import build feature, whether to use the full dump (e.g. contains all filter items) or not",
        default=False,
    )
    handle_cosmetics: CosmeticFilterType = _setting(
        SettingsCategory.LOOT,
        "Handle Cosmetics",
        "What should be done with cosmetic upgrades that do not match any filter",
        default=CosmeticFilterType.ignore,
    )
    handle_uniques: UnfilteredUniquesType = _setting(
        SettingsCategory.LOOT,
        "Unfiltered Unique Behavior",
        "What should be done with uniques that do not match any profile. Mythics are always favorited. If mark_as_favorite is unchecked then uniques that match a profile will not be favorited.",
        default=UnfilteredUniquesType.favorite,
    )
    ignore_escalation_sigils: bool = _setting(
        SettingsCategory.LOOT,
        "Ignore Escalation Sigils",
        "When filtering Sigils, should escalation sigils be ignored?",
        default=True,
    )
    keep_aspects: AspectFilterType = _setting(
        SettingsCategory.LOOT,
        "Aspect Upgrade Handling",
        "Whether to keep aspects that didn't match a filter",
        default=AspectFilterType.upgrade,
    )
    language: str = Field(
        default="enUS",
        description="Do not change. Only English is supported at this time",
        title="Language",
        json_schema_extra={
            HIDE_FROM_GUI_KEY: "True",
            LIVE_RELOAD_GROUP_KEY: "language",
            CATEGORY_KEY: SettingsCategory.SYSTEM,
        },
    )
    mark_as_favorite: bool = _setting(
        SettingsCategory.LOOT,
        "Mark Matched Items as Favorite",
        "Whether to favorite matched items or not",
        default=True,
    )
    max_stash_tabs: int = _setting(
        SettingsCategory.STASH, "Max Stash Tabs", "The maximum number of stash tabs available.", default=7
    )
    minimum_overlay_font_size: int = _setting(
        SettingsCategory.UI, "Overlay Text Size", "The minimum font size for the vision overlays.", default=12
    )
    move_to_inv_item_type: list[MoveItemsType] = _transfer_types("Move to Inventory Types")
    move_to_stash_item_type: list[MoveItemsType] = _transfer_types("Move to Stash Types")
    profiles: list[str] = _setting(
        SettingsCategory.PROFILES, "Active Filtering Profiles", "Which filter profiles should be run.", default=[]
    )
    run_vision_mode_on_startup: bool = _setting(
        SettingsCategory.AUTOMATION,
        "Auto-Start Vision Mode",
        "Whether to run vision mode on startup or not",
        default=True,
    )
    theme: ThemeType = _setting(SettingsCategory.UI, "Theme", "GUI Theme", default=ThemeType.dark)
    colorblind_mode: bool = _setting(
        SettingsCategory.UI, "Colorblind Accessible Palette", "Enable colorblind palette", default=False
    )
    vision_mode_type: VisionModeType = _setting(
        SettingsCategory.UI,
        "Vision Mode Type",
        "Should the vision mode use the slightly slower version that highlights matching affixes, or the immediate version that just shows text of the matches? Note: highlight_matches does not work with controllers.",
        default=VisionModeType.highlight_matches,
        reload_group="restart_app",
    )

    @field_validator("check_chest_tabs", mode="before")
    @classmethod
    def check_chest_tabs_index(cls, v: SettingInput) -> SettingInput:
        if isinstance(v, str):
            return [int(x) - 1 for x in v.split(",") if x.strip()]
        return v

    @field_serializer("check_chest_tabs", when_used="json")
    def serialize_check_chest_tabs(self, v: list[int]) -> list[int]:
        return [t + 1 for t in v]

    @model_validator(mode="after")
    def validate_stash_tabs(self) -> GeneralModel:
        self.__dict__["check_chest_tabs"] = sorted({t for t in self.check_chest_tabs if 0 <= t < self.max_stash_tabs})
        return self

    @field_validator("max_stash_tabs")
    @classmethod
    def check_max_stash_tabs(cls, v: int) -> int:
        if not VALID_MAX_STASH_TABS_MIN <= v <= VALID_MAX_STASH_TABS_MAX:
            msg = "must be 6 or 7"
            raise ValueError(msg)
        return v

    @field_validator("profiles", mode="before")
    @classmethod
    def check_profiles_is_list(cls, v: str | list[str]) -> list[str]:
        names = v.split(",") if isinstance(v, str) else v
        return [name.strip() for name in names if name.strip()]

    @field_validator("language")
    @classmethod
    def language_must_exist(cls, v: str) -> str:
        if v != "enUS":
            msg = "language not supported"
            raise ValueError(msg)
        return v

    @field_validator("minimum_overlay_font_size")
    @classmethod
    def font_size_in_range(cls, v: int) -> int:
        if not OVERLAY_FONT_SIZE_MIN <= v <= OVERLAY_FONT_SIZE_MAX:
            msg = "Font size must be between 10 and 20, inclusive"
            raise ValueError(msg)
        return v

    @field_validator("move_to_inv_item_type", "move_to_stash_item_type", mode="before")
    @classmethod
    def convert_move_item_type(cls, v: str | list[MoveItemsType]) -> list[MoveItemsType]:
        if not isinstance(v, str):
            return v
        out = []
        for name in v.split(","):
            if not (name := name.strip().lower()):
                continue
            try:
                out.append(MoveItemsType(name))
            except ValueError:
                MODULE_LOGGER.error("Invalid move item type: %s", name)
        return out
