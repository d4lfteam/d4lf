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
from src.importing.infinitybuilds.extraction import (
    _canonical_catalog_id,
    _convert_raw_to_affixes,
    _extract_build_data,
    _extract_build_title,
    _gear_variants,
    _normalize_aspect_name,
    _resolve_gear_data,
    _variant_gear,
)
from src.importing.infinitybuilds.paragon import (
    InfinityBuildsParagonCatalog,
    extract_infinitybuilds_paragon_steps,
    fetch_infinitybuilds_paragon_catalog,
)
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.importing.web import load_page, retry_undetected_browser_importer, validated_url
from src.perception import correct_name
from src.profiles import AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from lxml import etree
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.contracts import ImportOptions
    from src.importing.infinitybuilds.models import BuildData, GearPiece, ResolvedGearData
    from src.item import Affix

LOGGER = logging.getLogger(__name__)
BUILD_GUIDE_BASE_URL = "https://infinitybuilds.gg/"
URL_HINT = "an infinitybuilds.gg build link"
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
    if not (class_name := build_data["classId"]):
        LOGGER.error(msg := "No class name found")
        raise InfinityBuildsError(msg)
    if not (gear_variants := _gear_variants(build_data)):
        LOGGER.error(msg := "No gear found for this build")
        raise InfinityBuildsError(msg)
    selection = request.variant_selection if request.options.multi_build else None
    variants = [variant for variant_id, variant in gear_variants if selection is None or variant_id in selection]
    variant_gear = [_variant_gear(variant) for variant in variants]
    resolved = _resolve_gear_data(driver, class_name, [piece for gear in variant_gear for piece in gear])
    paragon_catalog: InfinityBuildsParagonCatalog | None = None
    if request.options.export_paragon:
        try:
            paragon_catalog = fetch_infinitybuilds_paragon_catalog(driver)
        except ValueError, ConnectionError:
            LOGGER.warning(
                "Could not fetch InfinityBuilds paragon catalog data, skipping paragon export.", exc_info=True
            )
    extracted_variants = []
    for variant, gear in zip(variants, variant_gear, strict=True):
        name = variant.get("name", "")
        extracted_variant = Variant(name=name, paragon_build_name=build_header or name)
        for piece in gear:
            _add_gear_piece(extracted_variant, piece, resolved, request.options)
        if paragon_catalog is not None:
            extracted_variant.paragon_steps = extract_infinitybuilds_paragon_steps(
                variant.get("paragon", {}), paragon_catalog, class_name
            )
        extracted_variants.append(extracted_variant)
    return save_build(
        ExtractedBuild("infinitybuilds", class_name, build_header, variants=extracted_variants), request, url
    )


def _add_gear_piece(variant: Variant, piece: GearPiece, resolved: ResolvedGearData, options: ImportOptions) -> None:
    item_id = _canonical_catalog_id(piece.get("itemId", ""))
    item = resolved.items.get(item_id, {})
    if not (item_name := item.get("label", "")):
        LOGGER.warning(f"Skipping {piece.get('slot')} because no item name was resolved.")
        return
    rarity = item.get("rarity", "")
    # The build's slot keys ("mainhand", "ring1") don't map 1:1 to item types; the catalog slot does.
    catalog_slot = item.get("slot", "")
    item_type = match_to_enum(ItemType, SLOT_QUALIFIER_REGEX.sub("", catalog_slot))
    if item_type is None:
        LOGGER.warning(f"Couldn't match item_type for slot {catalog_slot!r}. Please edit manually")
    affixes = _convert_raw_to_affixes(
        piece.get("affixes", []), resolved.affixes, options.import_greater_affixes, item_type=item_type
    )
    if item_type in (ItemType.Charm, ItemType.HoradricSeal):
        _add_talisman(variant, item_type, item_name, rarity, affixes, options.require_greater_affixes)
        return

    aspect_name = resolved.aspects.get(_canonical_catalog_id(piece.get("aspectId", "")), {}).get("label", "")
    if aspect_name and rarity == "legendary" and options.import_aspect_upgrades:
        normalized_aspect_name = _normalize_aspect_name(aspect_name)
        if normalized_aspect_name in GameCatalog().aspect_list:
            variant.aspect_upgrade_filters.append(normalized_aspect_name)
        else:
            LOGGER.warning(
                f"Legendary aspect '{aspect_name}' that is not in our aspect data, unable to add to AspectUpgrades."
            )
    item_filter = ItemFilterModel(item_type=[item_type] if item_type else [], min_power=100)
    is_unique_like = is_unique_like_rarity(rarity)
    if is_unique_like and item_id.startswith(RUNEWORD_CATALOG_ID_PREFIX):
        LOGGER.warning(
            f"Skipping unsupported runeword unique aspect for catalog item {item_id!r} ({item_name!r}); "
            "preserving supported affixes."
        )
    elif is_unique_like:
        try:
            item_filter.unique_aspect = [AspectUniqueFilterModel(name=item_name)]
        except ValueError:
            variant.omitted_unknown_unique = True
            LOGGER.warning(
                f"Unknown unique aspect {item_name!r} for catalog item {item_id!r}, please report a bug; "
                "preserving supported affixes."
            )
    if affixes:
        affixes = sorted(affixes, key=lambda affix: (affix.name, affix.type.value))
        item_filter.affix_pool = create_item_affix_pool(affixes=affixes, unique_like=is_unique_like)
        update_mingreateraffixcount(item_filter, options.require_greater_affixes)
    elif not item_filter.unique_aspect:
        LOGGER.warning(f"Skipping {piece.get('slot')} because it had no supported affixes.")
        return
    variant.affix_filters.append(item_filter)


def _add_talisman(
    variant: Variant, item_type: ItemType, item_name: str, rarity: str, affixes: list[Affix], require_gas: bool
) -> None:
    unique_name = item_name if is_unique_like_rarity(rarity) else None
    is_charm = item_type == ItemType.Charm
    set_name = _charm_set_name(item_name) if is_charm else None
    # The catalog calls set charms "normal".
    filter_rarity = match_to_enum(ItemRarity, "common" if is_charm and rarity == "normal" else rarity)
    if not affixes and unique_name is None and set_name is None and filter_rarity is None:
        LOGGER.warning(f"Skipping {item_name} because it had no supported affixes, unique aspect, set, or rarity.")
        return
    if is_charm:
        talisman = create_charm_filter(affixes, require_gas, unique_name, set_name)
        variant.charm_filters.append(talisman)
    else:
        talisman = create_seal_filter(affixes, require_gas, unique_name)
        variant.seal_filters.append(talisman)
    talisman.rarities = [filter_rarity] if filter_rarity else []


def _charm_set_name(label: str) -> str | None:
    set_name = correct_name(label.partition(" of ")[2])
    return set_name if set_name in GameCatalog().set_list else None
