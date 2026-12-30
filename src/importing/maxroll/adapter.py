import logging
from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemRarity, ItemType
from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata
from src.importing.filters import (
    create_charm_filter,
    create_item_affix_pool,
    create_seal_filter,
    is_unique_like_rarity,
    update_mingreateraffixcount,
)
from src.importing.maxroll.items import AffixResolver, find_item_rarity, find_item_type
from src.importing.maxroll.paragon import extract_maxroll_paragon_steps
from src.importing.maxroll.planner import BUILD_GUIDE_BASE_URL, PLANNER_BASE_URL, load_game_data, load_planner
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.importing.web import retry_importer, validated_url
from src.perception import correct_name
from src.profiles import AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from src.importing.contracts import ImportOptions
    from src.importing.maxroll.models import GameData, PlannerItem

LOGGER = logging.getLogger(__name__)
URL_HINT = "a maxroll build guide or maxroll planner url"


def fetch_variants_maxroll(request: ImportRequest) -> list[VariantMetadata]:
    if (url := validated_url(request, PLANNER_BASE_URL, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return []
    LOGGER.info(f"Loading {url} for variants")
    try:
        planner = load_planner(url)
    except ConnectionError:
        LOGGER.error("Couldn't get planner")
        return []
    return [
        VariantMetadata(id=str(index), name=profile.get("name") or f"Profile {index + 1}")
        for index, profile in planner.visible_profiles
    ]


@retry_importer
def import_maxroll(request: ImportRequest) -> ImportResult | None:
    if (url := validated_url(request, PLANNER_BASE_URL, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return None
    LOGGER.info(f"Loading {url}")
    try:
        planner = load_planner(url)
    except ConnectionError:
        LOGGER.error("Couldn't get planner")
        return None
    try:
        game_data = load_game_data()
    except ConnectionError:
        LOGGER.error("Couldn't get planner data")
        return None
    options = request.options
    if options.multi_build:
        selection = request.variant_selection
        profiles = [
            profile for index, profile in planner.visible_profiles if selection is None or str(index) in selection
        ]
    else:
        profiles = [planner.profiles[planner.profile_index]]
    resolver = AffixResolver(game_data, planner.class_name, import_greater_affixes=options.import_greater_affixes)
    variants = []
    for profile in profiles:
        name = profile.get("name") or ""
        variant = Variant(
            name=name,
            paragon_steps=extract_maxroll_paragon_steps(profile, game_data),
            paragon_build_name=f"{planner.name}_{name}" if name else planner.name,
        )
        for item_index in profile["items"].values():
            _add_item(variant, planner.items[str(item_index)], game_data, resolver, options)
        variants.append(variant)
    return save_build(
        ExtractedBuild("maxroll", planner.class_name, planner.name, planner.season, variants), request, url
    )


def _add_item(
    variant: Variant, item: PlannerItem, game_data: GameData, resolver: AffixResolver, options: ImportOptions
) -> None:
    game_item = game_data["items"].get(item["id"])
    item_type = find_item_type(game_item["type"]) if game_item is not None else None
    if game_item is None or item_type is None:
        LOGGER.warning(
            f"Couldn't find item type for {item['id']} from mapping data provided by Maxroll. Skipping item."
        )
        return
    if not (item_name := game_item.get("name") or item.get("name", "")):
        LOGGER.warning(f"Couldn't determine item name for {item['id']} from data provided by Maxroll. Skipping item.")
        return
    is_talisman = item_type in (ItemType.HoradricSeal, ItemType.Charm)
    if is_talisman and "explicits" not in item:
        LOGGER.warning(
            f"Maxroll is providing unreliable data for Seals/Charms, skipping a {item_type.value} for this build."
        )
        return
    rarity = find_item_rarity(game_item)
    affixes = resolver.resolve(item.get("explicits", []), item_type)
    if is_talisman:
        unique_name = correct_name(item_name) if is_unique_like_rarity(rarity) else None
        set_name = correct_name(game_data["itemSets"][game_item["set"]]["name"]) if rarity == ItemRarity.Set else None
        if not affixes and unique_name is None and set_name is None:
            LOGGER.warning(f"Skipping {item_name} because it had no supported affixes, unique aspect, or set name.")
        elif item_type == ItemType.Charm:
            variant.charm_filters.append(
                create_charm_filter(affixes, options.require_greater_affixes, unique_name, set_name)
            )
        else:
            variant.seal_filters.append(create_seal_filter(affixes, options.require_greater_affixes, unique_name))
        return

    if rarity == ItemRarity.Legendary and options.import_aspect_upgrades:
        _add_aspect_upgrade(variant, item, resolver)
    item_filter = ItemFilterModel(item_type=[item_type], min_power=100)
    if is_unique_like_rarity(rarity):
        try:
            item_filter.unique_aspect = [AspectUniqueFilterModel(name=correct_name(item_name))]
        except ValueError:
            LOGGER.exception(f"Unknown unique aspect {item_name}, please report a bug.")
    if affixes:
        item_filter.affix_pool = create_item_affix_pool(affixes, unique_like=is_unique_like_rarity(rarity))
        update_mingreateraffixcount(item_filter, options.require_greater_affixes)
    elif not item_filter.unique_aspect:
        LOGGER.warning(f"Skipping {item_name} because it had no supported affixes or unique aspect.")
        return
    variant.affix_filters.append(item_filter)


def _add_aspect_upgrade(variant: Variant, item: PlannerItem, resolver: AffixResolver) -> None:
    references = item.get("aspects", [])
    if not references or (aspect := resolver.legendary_aspect(references[0])) is None:
        return
    if aspect in GameCatalog().aspect_list:
        variant.aspect_upgrade_filters.append(aspect)
    else:
        LOGGER.warning(
            f"Found legendary aspect '{aspect}' that is not in our aspect data, unable to add to AspectUpgrades. Please report a bug."
        )
