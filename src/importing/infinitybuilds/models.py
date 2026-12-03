from dataclasses import dataclass
from typing import TypedDict


class _RawAffix(TypedDict, total=False):
    affixId: str
    tempered: bool
    swapped: bool
    greater: bool
    value: int | float


class _GearPiece(TypedDict, total=False):
    kind: str
    itemId: str
    aspectId: str
    slot: str
    affixes: list[_RawAffix]


class RawTalisman(TypedDict, total=False):
    seal: str | None
    charms: list[str | None]
    charmAffixes: list[list[str | None]]
    charmAffixValues: list[list[int | float | None]]
    charmAffixGreater: list[list[bool | None]]


class _ParagonSlot(TypedDict, total=False):
    boardId: str
    rotation: int


class ParagonData(TypedDict, total=False):
    activeNodes: list[str]
    slots: list[_ParagonSlot]
    glyphs: dict[str, str | None]


class _VariantData(TypedDict, total=False):
    id: str
    name: str
    gear: list[_GearPiece]
    paragon: ParagonData
    talisman: list[_GearPiece]


class BuildData(TypedDict):
    classId: str
    variants: list[_VariantData]


class _ValueRange(TypedDict, total=False):
    max: int | float


class _CatalogItem(TypedDict, total=False):
    id: str
    sourceId: str
    label: str
    rarity: str
    slot: str


class _CatalogAspect(TypedDict, total=False):
    id: str
    label: str


class _CatalogAffix(TypedDict, total=False):
    id: str
    label: str
    greaterAffixEligible: bool
    valueRange: _ValueRange


class GearCatalog(TypedDict, total=False):
    items: list[_CatalogItem]
    aspects: list[_CatalogAspect]
    affixes: list[_CatalogAffix]


@dataclass
class _ResolvedGearData:
    items: dict[str, _CatalogItem]
    aspects: dict[str, _CatalogAspect]
    affixes: dict[str, _CatalogAffix]
