import logging
import re
from typing import TYPE_CHECKING

from selenium.common.exceptions import TimeoutException

from src.game_data import GameCatalog, ItemRarity, ItemType
from src.importing.contracts import ImportRequest, ImportResult, ImportSourceError, VariantMetadata
from src.importing.filters import (
    create_charm_filter,
    create_item_affix_pool,
    create_seal_filter,
    is_unique_like_rarity,
    match_to_enum,
    update_mingreateraffixcount,
)
from src.importing.infinitybuilds._talisman import _charm_set_name
from src.importing.infinitybuilds.extraction import (
    _canonical_catalog_id,
    _convert_raw_to_affixes,
    _extract_build_data,
    _extract_build_title,
    _normalize_aspect_name,
    _resolve_gear_data,
)
from src.importing.infinitybuilds.paragon import (
    InfinityBuildsParagonCatalog,
    extract_infinitybuilds_paragon_steps,
    fetch_infinitybuilds_paragon_catalog,
)
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.importing.web import load_page, retry_undetected_browser_importer, validated_url
from src.profiles import AspectUniqueFilterModel, CharmFilterModel, ItemFilterModel, SealFilterModel

if TYPE_CHECKING:
    from collections.abc import Sequence

    from lxml import etree
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.infinitybuilds.models import BuildData, _GearPiece, _ResolvedGearData, _VariantData
LOGGER = logging.getLogger(__name__)
LOGGER.propagate = True
BUILD_GUIDE_BASE_URL = "https://infinitybuilds.gg/"
URL_HINT = "an infinitybuilds.gg build link"
ASPECT_UPGRADE_RARITIES = {"legendary"}
RUNEWORD_CATALOG_ID_PREFIX = "item-runeword-"
# Catalog slots can carry a qualifier, e.g. "Tome (Off-Hand)".
SLOT_QUALIFIER_REGEX = re.compile(r"\s*\(.*\)\s*$")


class InfinityBuildsError(ImportSourceError):
    pass


def _build_page_ready(driver: WebDriver) -> bool:
    source = driver.page_source
    if 'data-translate="block_headline"' in source:
        message = "Cloudflare blocked access to InfinityBuilds. Open the build in your browser to check access."
        raise InfinityBuildsError(message)
    return "classId" in source and "variants" in source


def _load_build_page(url: str, driver: WebDriver) -> tuple[etree._Element, BuildData | None]:
    try:
        raw_html_data = load_page(driver, url, wait_xpaths=(), timeout=15, ready=_build_page_ready)
    except TimeoutException as error:
        source = driver.page_source
        if "<title>Just a moment...</title>" in source and "/cdn-cgi/challenge-platform/" in source:
            message = (
                "InfinityBuilds stayed on a Cloudflare security check. Open the build in your browser to check access."
            )
            raise InfinityBuildsError(message) from error
        raise
    return raw_html_data, _extract_build_data(raw_html_data)


@retry_undetected_browser_importer
def fetch_variants_infinitybuilds(request: ImportRequest, driver: WebDriver) -> list[VariantMetadata]:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return []
    LOGGER.info(f"Loading {url} for variants")
    _raw_html_data, build_data = _load_build_page(url, driver)
    if build_data is None:
        return []
    return [
        VariantMetadata(id=variant_id, name=variant.get("name") or f"Variant {variant_id}")
        for variant_id, variant in _gear_variants(build_data)
    ]


def _gear_variants(build_data: BuildData) -> list[tuple[str, _VariantData]]:
    variants = [variant for variant in build_data.get("variants") or [] if variant.get("gear", [])]
    return [(str(variant.get("id") or index), variant) for index, variant in enumerate(variants)]


@retry_undetected_browser_importer
def import_infinitybuilds(request: ImportRequest, driver: WebDriver) -> ImportResult | None:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return None
    LOGGER.info(f"Loading {url}")
    raw_html_data, build_data = _load_build_page(url, driver)
    if build_data is None:
        message = "No build data found in the InfinityBuilds page"
        raise InfinityBuildsError(message)
    build_header = _extract_build_title(raw_html_data)
    class_name = build_data.get("classId", "")
    if not class_name:
        LOGGER.error(msg := "No class name found")
        raise InfinityBuildsError(msg)
    if not (gear_variants := _gear_variants(build_data)):
        LOGGER.error(msg := "No gear found for this build")
        raise InfinityBuildsError(msg)
    selection = request.variant_selection if request.options.multi_build else None
    variants = [variant for variant_id, variant in gear_variants if selection is None or variant_id in selection]
    variant_gear = [variant["gear"] + variant.get("talisman", []) for variant in variants]
    resolved = _resolve_gear_data(driver, class_name, [piece for gear in variant_gear for piece in gear])
    paragon_catalog: InfinityBuildsParagonCatalog | None = None
    if request.options.export_paragon:
        try:
            paragon_catalog = fetch_infinitybuilds_paragon_catalog(driver)
        except TypeError, ValueError, ConnectionError:
            LOGGER.warning(
                "Could not fetch InfinityBuilds paragon catalog data, skipping paragon export.", exc_info=True
            )
    extracted_variants = []
    for variant, gear in zip(variants, variant_gear, strict=True):
        extracted_variant = _build_variant_for_gear(gear=gear, resolved=resolved, request=request)
        extracted_variant.name = variant.get("name", "")
        if paragon_catalog is not None:
            extracted_variant.paragon_steps = extract_infinitybuilds_paragon_steps(
                variant.get("paragon") or {}, paragon_catalog, class_name
            )
        extracted_variant.paragon_build_name = build_header or extracted_variant.name
        extracted_variants.append(extracted_variant)
    return save_build(
        ExtractedBuild("infinitybuilds", class_name, build_header, variants=extracted_variants), request, url
    )


def _build_variant_for_gear(gear: Sequence[_GearPiece], resolved: _ResolvedGearData, request: ImportRequest) -> Variant:
    finished_filters: list[ItemFilterModel] = []
    charm_filters: list[CharmFilterModel] = []
    seal_filters: list[SealFilterModel] = []
    aspect_upgrade_filters: list[str] = []
    for raw_gear_piece in gear:
        gear_piece = raw_gear_piece
        item_id = _canonical_catalog_id(gear_piece.get("itemId"))
        item = resolved.items.get(item_id, {})
        item_name = item.get("label", "")
        if not item_name:
            LOGGER.warning(f"Skipping {gear_piece.get('slot')} because no item name was resolved.")
            continue
        rarity = item.get("rarity", "")
        is_unique_like = is_unique_like_rarity(rarity)
        is_runeword = item_id is not None and item_id.startswith(RUNEWORD_CATALOG_ID_PREFIX)
        # Use the resolved catalog slot name (e.g. "Sword", "Ring", "Chest Armor") rather than the
        # build's internal slot key (e.g. "mainhand", "ring1", "chest") which doesn't map 1:1.
        catalog_slot = item.get("slot", "")
        item_type = match_to_enum(ItemType, SLOT_QUALIFIER_REGEX.sub("", catalog_slot))
        if item_type is None:
            LOGGER.warning(f"Couldn't match item_type for slot {catalog_slot!r}. Please edit manually")
        aspect_id = _canonical_catalog_id(gear_piece.get("aspectId"))
        aspect_name = resolved.aspects.get(aspect_id, {}).get("label", "") if aspect_id is not None else ""
        if aspect_name and rarity in ASPECT_UPGRADE_RARITIES and request.options.import_aspect_upgrades:
            normalized_aspect_name = _normalize_aspect_name(aspect_name)
            if normalized_aspect_name in GameCatalog().aspect_list:
                aspect_upgrade_filters.append(normalized_aspect_name)
            else:
                LOGGER.warning(
                    f"Legendary aspect '{aspect_name}' that is not in our aspect data, unable to add to AspectUpgrades."
                )
        affixes = _convert_raw_to_affixes(
            gear_piece.get("affixes") or [],
            resolved.affixes,
            request.options.import_greater_affixes,
            item_type=item_type,
        )
        if item_type == ItemType.Charm:
            unique_name = item_name if is_unique_like and item_name else None
            set_name = _charm_set_name(item_name)
            charm_rarity = match_to_enum(ItemRarity, "common" if rarity == "normal" else rarity)
            if not affixes and unique_name is None and set_name is None and charm_rarity is None:
                LOGGER.warning(
                    f"Skipping {item_name} because it had no supported affixes, unique aspect, set, or rarity."
                )
                continue
            charm_filter = create_charm_filter(
                affixes=affixes,
                require_gas=request.options.require_greater_affixes,
                unique_name=unique_name,
                set_name=set_name,
            )
            charm_filter.rarities = [charm_rarity] if charm_rarity else []
            charm_filters.append(charm_filter)
            continue
        if item_type == ItemType.HoradricSeal:
            unique_name = item_name if is_unique_like and item_name else None
            seal_rarity = match_to_enum(ItemRarity, rarity)
            if not affixes and unique_name is None and seal_rarity is None:
                LOGGER.warning(f"Skipping {item_name} because it had no supported affixes, unique aspect, or rarity.")
                continue
            seal_filter = create_seal_filter(
                affixes=affixes, require_gas=request.options.require_greater_affixes, unique_name=unique_name
            )
            seal_filter.rarities = [seal_rarity] if seal_rarity else []
            seal_filters.append(seal_filter)
            continue
        item_filter = ItemFilterModel()
        item_filter.item_type = [item_type] if item_type else []
        if is_unique_like and not is_runeword:
            item_filter.unique_aspect = [AspectUniqueFilterModel(name=item_name)]
        elif is_runeword and is_unique_like:
            LOGGER.warning(
                f"Skipping unsupported runeword unique aspect for catalog item {item_id!r} ({item_name!r}); "
                "preserving supported affixes."
            )
        if not affixes and not item_filter.unique_aspect:
            LOGGER.warning(f"Skipping {gear_piece.get('slot')} because it had no supported affixes.")
            continue
        if affixes:
            affixes = sorted(affixes, key=lambda affix: (affix.name, affix.type.value))
            item_filter.affix_pool = create_item_affix_pool(affixes=affixes, unique_like=is_unique_like)
            update_mingreateraffixcount(item_filter, request.options.require_greater_affixes)
        item_filter.min_power = 100
        finished_filters.append(item_filter)
    return Variant(
        affix_filters=finished_filters,
        charm_filters=charm_filters,
        seal_filters=seal_filters,
        aspect_upgrade_filters=aspect_upgrade_filters,
    )
