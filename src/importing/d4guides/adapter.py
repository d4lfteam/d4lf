import logging
import re
from typing import TYPE_CHECKING, TypedDict, cast
from urllib.parse import parse_qs, urlparse

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing.contracts import ImportOptions, ImportRequest, ImportResult, ImportSourceError, VariantMetadata
from src.importing.d4guides.affixes import to_affix
from src.importing.d4guides.paragon import ParagonBoard, paragon_steps
from src.importing.d4guides.talisman import TalismanCatalog, TalismanSetup, add_talismans, load_talisman_catalog
from src.importing.filters import (
    create_item_affix_pool,
    fix_offhand_type,
    update_mingreateraffixcount,
    weapon_slot_name_hint,
)
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.importing.web import get_with_retry
from src.perception import correct_name
from src.profiles import AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from src.item import Affix

LOGGER = logging.getLogger(__name__)
BUILD_API_URL = "https://d4guides.gg/api/v1/builds.php?id={}"
BUILD_ID_PATTERN = re.compile(r'data-build-id="([^"]+)"')
OFFHAND_SLOT = "10"
SLOT_TYPES = {
    "1": ItemType.Helm,
    "2": ItemType.ChestArmor,
    "3": ItemType.Gloves,
    "4": ItemType.Legs,
    "5": ItemType.Boots,
    "6": ItemType.Amulet,
    "7": ItemType.Ring,
    "8": ItemType.Ring,
    "13": ItemType.Shield,
}
PRIMARY_CORE_STATS = {
    "Barbarian": "strength",
    "Druid": "willpower",
    "Necromancer": "intelligence",
    "Paladin": "strength",
    "Rogue": "dexterity",
    "Sorcerer": "intelligence",
    "Spiritborn": "dexterity",
    "Warlock": "willpower",
}


class D4GuidesError(ImportSourceError):
    pass


class _Stat(TypedDict):
    text: str
    ga: bool


class _GearPiece(TypedDict):
    itemName: str
    itemRarity: str
    aspectName: str | None
    stats: list[_Stat]


class _Variant(TypedDict):
    id: int
    slug: str
    name: str
    gear_setup: dict[str, _GearPiece]
    paragon_setup: list[ParagonBoard]
    talisman_setup: TalismanSetup


class _Build(TypedDict):
    class_name: str
    title: str
    season: int
    variants: list[_Variant]


class _BuildResponse(TypedDict):
    data: _Build


def _item_types(slot: str, item_name: str, class_name: str) -> list[ItemType]:
    if (item_type := SLOT_TYPES.get(slot)) is not None:
        return [item_type]
    if slot == OFFHAND_SLOT and (offhand := fix_offhand_type(item_name, class_name)) is not None:
        return [offhand]
    if slot == OFFHAND_SLOT and class_name == "Necromancer":
        return [ItemType.Focus, ItemType.Shield]
    return list(WEAPON_TYPES)


def _affix(stat: _Stat, class_name: str, options: ImportOptions) -> Affix | None:
    text = PRIMARY_CORE_STATS[class_name] if stat["text"] == "Primary Core Stat" else stat["text"]
    return to_affix(text, GameCatalog().affix_dict, greater=stat["ga"] and options.import_greater_affixes)


def _add_gear(result: Variant, slot: str, piece: _GearPiece, class_name: str, options: ImportOptions) -> None:
    unique_name = None
    if piece["itemRarity"] in {"unique", "mythic_unique"}:
        unique_name = correct_name(piece["itemName"])
        if unique_name not in GameCatalog().aspect_unique_dict:
            LOGGER.warning("Skipping unsupported D4Guides unique: %s", piece["itemName"])
            return
    affixes = [affix for stat in piece["stats"] if (affix := _affix(stat, class_name, options)) is not None]
    item_filter = ItemFilterModel(
        affix_pool=create_item_affix_pool(affixes, unique_like=unique_name is not None),
        item_type=_item_types(slot, piece["itemName"], class_name),
        unique_aspect=[AspectUniqueFilterModel(name=unique_name)] if unique_name is not None else [],
    )
    if item_filter.affix_pool:
        update_mingreateraffixcount(item_filter, options.require_greater_affixes)
    if item_filter.affix_pool or item_filter.unique_aspect:
        result.affix_filters.append(item_filter)
        result.affix_filter_name_hints.append(weapon_slot_name_hint(item_filter, "Weapon"))
    aspect = (
        correct_name(piece["aspectName"].lower().replace("aspect", "").strip())
        if piece["aspectName"] is not None
        else ""
    )
    if aspect in GameCatalog().aspect_list:
        result.aspect_upgrade_filters.append(aspect)


def _variant(raw: _Variant, class_name: str, catalog: TalismanCatalog | None, options: ImportOptions) -> Variant:
    result = Variant(name=raw["name"])
    for slot, piece in raw["gear_setup"].items():
        if slot.isdigit():
            _add_gear(result, slot, piece, class_name, options)
    if options.export_paragon:
        result.paragon_steps = paragon_steps(raw["paragon_setup"], class_name)
    if catalog is not None:
        add_talismans(result, raw["talisman_setup"], catalog, options)
    return result


class D4GuidesImportSource:
    name = "d4guides"

    def __init__(self) -> None:
        self._build: _Build | None = None

    def _load(self, url: str) -> _Build:
        if self._build is None:
            match = BUILD_ID_PATTERN.search(get_with_retry(url).text)
            if match is None:
                msg = "No build ID found in the D4Guides page"
                raise D4GuidesError(msg)
            self._build = cast("_BuildResponse", get_with_retry(BUILD_API_URL.format(match.group(1))).json())["data"]
        return self._build

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        return [VariantMetadata(id=str(raw["id"]), name=raw["name"]) for raw in self._load(request.url)["variants"]]

    def import_build(self, request: ImportRequest) -> ImportResult:
        build = self._load(request.url)
        options = request.options
        if options.multi_build:
            selection = request.variant_selection
            raw_variants = [raw for raw in build["variants"] if selection is None or str(raw["id"]) in selection]
        else:
            slug = parse_qs(urlparse(request.url).query).get("v", [""])[0]
            raw_variants = [next((raw for raw in build["variants"] if raw["slug"] == slug), build["variants"][0])]
        catalog = load_talisman_catalog(request.url) if options.import_seals or options.import_charms else None
        variants = [_variant(raw, build["class_name"], catalog, options) for raw in raw_variants]
        extracted = ExtractedBuild(self.name, build["class_name"], build["title"], str(build["season"]), variants)
        return save_build(extracted, request, request.url)
