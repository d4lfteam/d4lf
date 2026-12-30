import enum
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.game_data import ItemRarity, ItemType


class AffixType(enum.Enum):
    greater = enum.auto()
    inherent = enum.auto()
    normal = enum.auto()
    tempered = enum.auto()


class SeasonalAttribute(enum.Enum):
    bloodied = "bloodied"
    sanctified = "sanctified"


@dataclass
class Affix:
    max_value: float | None = None
    min_value: float | None = None
    name: str = ""
    text: str = field(default="", compare=False)
    type: AffixType = AffixType.normal
    value: float | None = None


@dataclass
class Aspect:
    name: str
    min_value: float | None = field(default=None, compare=False)
    max_value: float | None = field(default=None, compare=False)
    text: str = field(default="", compare=False)
    value: float | None = None


@dataclass
class Item:
    affixes: list[Affix] = field(default_factory=list)
    aspect: Aspect | None = None
    codex_upgrade: bool = False
    cosmetic_upgrade: bool = False
    inherent: list[Affix] = field(default_factory=list)
    is_ancestral: bool = False
    is_in_shop: bool = False
    item_type: ItemType | None = None
    name: str | None = None
    original_name: str | None = field(default=None, compare=False)
    power: int | None = None
    rarity: ItemRarity | None = None
    seasonal_attribute: SeasonalAttribute | None = None
    set: str | None = None


@dataclass
class MatchedFilter:
    profile: str
    matched_affixes: list[Affix] = field(default_factory=list)
    aspect_match: bool = False
    set_match: bool = False
    missing_affixes: list[str] = field(default_factory=list)


@dataclass
class FilterResult:
    keep: bool = False
    matched: list[MatchedFilter] = field(default_factory=list)
    skipped: bool = False
