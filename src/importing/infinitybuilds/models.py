from dataclasses import dataclass
from typing import TypedDict


class RawAffix(TypedDict, total=False):
    affixId: str
    tempered: bool
    greater: bool
    value: int | float


class GearPiece(TypedDict, total=False):
    itemId: str
    aspectId: str
    slot: str
    affixes: list[RawAffix]


class RawTalisman(TypedDict, total=False):
    seal: str | None
    sealAffixes: list[str | None]
    sealAffixValues: list[int | float | None]
    sealAffixGreater: list[bool | None]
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


class VariantData(TypedDict, total=False):
    id: str
    name: str
    gear: list[GearPiece]
    paragon: ParagonData
    # The page emits the string "$undefined" for a build without talismans.
    talisman: RawTalisman | str


class BuildData(TypedDict):
    classId: str
    variants: list[VariantData]


class _ValueRange(TypedDict, total=False):
    max: int | float


class CatalogItem(TypedDict, total=False):
    id: str
    sourceId: str
    label: str
    rarity: str
    slot: str


class CatalogAspect(TypedDict, total=False):
    id: str
    label: str


class CatalogAffix(TypedDict, total=False):
    id: str
    label: str
    resolvedDescription: str
    greaterAffixEligible: bool
    valueRange: _ValueRange


class GearCatalog(TypedDict, total=False):
    items: list[CatalogItem]
    aspects: list[CatalogAspect]
    affixes: list[CatalogAffix]


@dataclass
class ResolvedGearData:
    items: dict[str, CatalogItem]
    aspects: dict[str, CatalogAspect]
    affixes: dict[str, CatalogAffix]
