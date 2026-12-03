import logging
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, cast
from urllib.parse import urlparse

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.options import PageLoadStrategy

from src.game_data import WEAPON_TYPES, GameCatalog, ItemRarity, ItemType
from src.importing.contracts import ImportRequest, ImportResult, ImportSourceError, VariantMetadata
from src.importing.conversion import as_string_keyed_mapping
from src.importing.d4guides.browser import BrowserTalismanSnapshot, extract_talisman_snapshot, variant_url
from src.importing.d4guides.catalog import D4GuidesCatalogs
from src.importing.d4guides.paragon import extract_paragon_steps
from src.importing.d4guides.stats import GEAR_SLOT_TYPES, primary_core_stat
from src.importing.d4guides.talisman import add_talisman
from src.importing.filters import (
    fix_offhand_type,
    fix_weapon_type,
    get_class_name,
    match_to_enum,
    update_mingreateraffixcount,
)
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.importing.web import get_with_retry, setup_webdriver
from src.item import Affix, AffixType
from src.profiles import AffixFilterCountModel, AffixFilterModel, AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
BASE_URL = "https://d4guides.gg"
BUILD_ID_PATTERN = re.compile(r'data-build-id=["\']([^"\']+)["\']')


class D4GuidesError(ImportSourceError):
    pass


def _objects(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, Sequence) or isinstance(value, str):
        return []
    return [as_string_keyed_mapping(item) for item in value if isinstance(item, Mapping)]


def _normalized(value: str) -> str:
    value = value.casefold().replace("\u2019", "").replace("'", "")
    value = re.sub(r"^[+\-\d.,\[\]\s%x\u00d7]+", "", value)
    value = re.sub(r"^(?:skill\s+)?ranks?\s+to\s+", "to ", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _known_name(value: str, names: Mapping[str, str]) -> str | None:
    target = _normalized(value)
    return next((key for key, label in names.items() if target in {_normalized(key), _normalized(label)}), None)


def _known_aspect(value: str) -> str | None:
    normalized = value.casefold().replace("'", "").replace(",", "").replace(" ", "_")
    catalog = GameCatalog()
    if normalized in catalog.aspect_unique_dict:
        return normalized
    return next((name for name in catalog.aspect_list if _normalized(name) == _normalized(value)), None)


def _known_unique(value: str) -> str | None:
    normalized = value.casefold().replace("'", "").replace(",", "").replace(" ", "_")
    return normalized if normalized in GameCatalog().aspect_unique_dict else None


def _rarity(value: str) -> ItemRarity | None:
    return match_to_enum(ItemRarity, value.replace("_unique", ""), check_keys=True)


def _catalog_item_type(entry: JsonObject, item_name: str, class_name: str) -> ItemType | None:
    raw_slot = entry.get("gear_slot_id") or entry.get("slot_id")
    if raw_slot is not None and (fixed := GEAR_SLOT_TYPES.get(str(raw_slot))) is not None:
        return fixed
    for field in ("slot_name", "gear_slot_name", "slot", "type"):
        if (value := str(entry.get(field) or "")) and (item_type := match_to_enum(ItemType, value, check_keys=True)):
            return item_type
    return fix_weapon_type(item_name) or fix_offhand_type(item_name, class_name)


def _item_type(
    slot: str, item_name: str, item_id: str | None, stats: JsonValue, class_name: str, catalogs: D4GuidesCatalogs
) -> list[ItemType]:
    if fixed := GEAR_SLOT_TYPES.get(slot):
        return [fixed]
    if weapon := fix_weapon_type(item_name) or fix_weapon_type(f"1h {item_name}"):
        return [weapon]
    if slot == "10" and (offhand := fix_offhand_type(item_name, class_name)):
        return [offhand]
    if slot == "10" and any("block chance" in str(stat.get("text") or "").casefold() for stat in _objects(stats)):
        return [ItemType.Shield]
    if item_id is not None and (catalog_type := _catalog_item_type(catalogs.item(item_id), item_name, class_name)):
        return [catalog_type]
    return list(WEAPON_TYPES) + ([ItemType.Shield] if slot == "10" else [])


def _affixes(stats: JsonValue, request: ImportRequest, class_name: str) -> list[Affix]:
    result: list[Affix] = []
    for stat in _objects(stats):
        text = str(stat.get("text") or "")
        name = (
            primary_core_stat(class_name)
            if _normalized(text) == "primary core stat"
            else _known_name(text, GameCatalog().affix_dict)
        )
        if name is None:
            LOGGER.info("Skipping unsupported D4Guides affix: %s", text)
            continue
        greater = bool(stat.get("ga")) and request.options.import_greater_affixes
        result.append(Affix(name=name, text=text, type=AffixType.greater if greater else AffixType.normal))
    return result


def _affix_pool(affixes: list[Affix], unique_like: bool) -> list[AffixFilterCountModel]:
    if not affixes:
        return []
    return [
        AffixFilterCountModel(
            count=[
                AffixFilterModel(name=affix.name, want_greater=affix.type == AffixType.greater) for affix in affixes
            ],
            min_count=1 if unique_like else min(3, len(affixes)),
        )
    ]


def _gear_variant(
    raw: JsonObject,
    request: ImportRequest,
    class_name: str,
    catalogs: D4GuidesCatalogs,
    browser_talisman: BrowserTalismanSnapshot | None,
) -> Variant:
    result = Variant(name=str(raw.get("name") or raw.get("name_en") or "Default"))
    gear = as_string_keyed_mapping(raw.get("gear_setup"))
    for slot, raw_piece in gear.items():
        if slot.startswith("_") or not isinstance(raw_piece, Mapping):
            continue
        piece = as_string_keyed_mapping(raw_piece)
        item_name = str(piece.get("itemName") or "")
        raw_item_id = piece.get("itemId")
        item_id = str(raw_item_id) if raw_item_id is not None else None
        rarity = _rarity(str(piece.get("itemRarity") or ""))
        unique_name = _known_unique(item_name) if rarity in {ItemRarity.Unique, ItemRarity.Mythic} else None
        affixes = _affixes(piece.get("stats"), request, class_name)
        item_types = _item_type(slot, item_name, item_id, piece.get("stats"), class_name, catalogs)
        item_filter = ItemFilterModel(
            affix_pool=_affix_pool(affixes, unique_name is not None),
            item_type=item_types,
            rarities=[rarity] if rarity is not None else [],
            unique_aspect=[AspectUniqueFilterModel(name=unique_name)] if unique_name is not None else [],
        )
        if item_filter.affix_pool:
            update_mingreateraffixcount(item_filter, request.options.require_greater_affixes)
        if item_filter.affix_pool or item_filter.unique_aspect:
            result.affix_filters.append(item_filter)
            result.affix_filter_name_hints.append("Weapon" if item_filter.item_type == WEAPON_TYPES else None)
        aspect_name = str(piece.get("aspectName") or "")
        if aspect_name and (aspect := _known_aspect(aspect_name)) is not None:
            result.aspect_upgrade_filters.append(aspect)
    if request.options.export_paragon:
        result.paragon_steps = extract_paragon_steps(raw.get("paragon_setup"), class_name)
    if request.options.import_charms or request.options.import_seals:
        add_talisman(result, raw, catalogs, request, browser_talisman)
    return result


def _talisman_ids(raw: JsonObject, request: ImportRequest) -> tuple[str | None, list[str]]:
    setup = as_string_keyed_mapping(raw.get("talisman_setup"))
    raw_seal = setup.get("seal_id")
    seal_id = str(raw_seal) if request.options.import_seals and raw_seal is not None else None
    raw_charms = setup.get("charms")
    charm_ids = []
    if request.options.import_charms and isinstance(raw_charms, Sequence) and not isinstance(raw_charms, str):
        for charm in raw_charms:
            charm_id = charm.get("id") if isinstance(charm, Mapping) else charm
            if charm_id is not None:
                charm_ids.append(str(charm_id))
    return seal_id, charm_ids


def _browser_talismans(
    url: str, variants: list[JsonObject], request: ImportRequest
) -> dict[str, BrowserTalismanSnapshot]:
    requested = [(variant, *_talisman_ids(variant, request)) for variant in variants]
    requested = [(variant, seal_id, charms) for variant, seal_id, charms in requested if seal_id is not None or charms]
    if not requested:
        return {}
    try:
        driver = setup_webdriver(PageLoadStrategy.none)
    except WebDriverException:
        LOGGER.warning("Could not start a browser for D4Guides Talisman import; using API fallback.", exc_info=True)
        return {}
    result = {}
    try:
        for variant, seal_id, charm_ids in requested:
            identifier = str(variant.get("id") or "")
            slug = str(variant.get("slug") or "")
            try:
                result[identifier] = extract_talisman_snapshot(driver, variant_url(url, slug), seal_id, charm_ids)
            except WebDriverException:
                LOGGER.warning(
                    "Could not read the rendered D4Guides Talisman for variant %r; using API fallback.",
                    variant.get("name") or slug,
                    exc_info=True,
                )
    finally:
        driver.quit()
    return result


class D4GuidesImportSource:
    name = "d4guides"

    def __init__(self) -> None:
        self._url = ""
        self._build: JsonObject = {}
        self._catalogs: D4GuidesCatalogs | None = None

    def _load(self, url: str) -> JsonObject:
        host = (urlparse(url).hostname or "").casefold()
        if host not in {"d4guides.gg", "www.d4guides.gg"}:
            msg = "Invalid D4Guides URL"
            raise D4GuidesError(msg)
        if self._url == url and self._build:
            return self._build
        html = get_with_retry(url).text
        match = BUILD_ID_PATTERN.search(html)
        if match is None:
            msg = "No build ID found in the D4Guides page"
            raise D4GuidesError(msg)
        envelope = cast("JsonObject", get_with_retry(f"{BASE_URL}/api/v1/builds.php?id={match.group(1)}").json())
        build = as_string_keyed_mapping(envelope.get("data"))
        if not build:
            msg = "No build data returned by D4Guides"
            raise D4GuidesError(msg)
        self._url, self._build = url, build
        return build

    @staticmethod
    def _variants(build: JsonObject) -> list[JsonObject]:
        variants = _objects(build.get("variants"))
        return variants or [build | {"id": "default", "name": "Default"}]

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        return [
            VariantMetadata(id=str(variant.get("id") or index), name=str(variant.get("name") or "Default"))
            for index, variant in enumerate(self._variants(self._load(request.url)))
        ]

    def import_build(self, request: ImportRequest) -> ImportResult:
        build = self._load(request.url)
        class_name = str(build.get("class_name") or build.get("className") or get_class_name(request.url))
        class_id = str(build.get("class_id") or "")
        if self._catalogs is None:
            self._catalogs = D4GuidesCatalogs(class_id)
        selected = request.variant_selection if request.options.multi_build else None
        raw_variants = [
            variant
            for index, variant in enumerate(self._variants(build))
            if selected is None or str(variant.get("id") or index) in selected
        ]
        browser_talismans = _browser_talismans(request.url, raw_variants, request)
        variants = [
            _gear_variant(
                variant, request, class_name, self._catalogs, browser_talismans.get(str(variant.get("id") or ""))
            )
            for variant in raw_variants
        ]
        variants = [
            variant
            for variant in variants
            if variant.affix_filters
            or variant.charm_filters
            or variant.seal_filters
            or variant.aspect_upgrade_filters
            or variant.paragon_steps
        ]
        if not variants:
            msg = "No supported D4LF data found in the selected D4Guides variants"
            raise D4GuidesError(msg)
        title = str(build.get("title") or build.get("name") or "")
        for variant in variants:
            variant.paragon_build_name = title or variant.name
        season = str(build.get("season") or "")
        return save_build(ExtractedBuild(self.name, class_name, title, season, variants), request, request.url)
