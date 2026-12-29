import logging
import re
from typing import TYPE_CHECKING

from pydantic import ValidationError

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing.d4builds.constants import (
    BUILD_OVERVIEW_XPATH,
    GA_XPATH,
    ITEM_SLOT_XPATH,
    ITEM_STATS_XPATH,
    SANCTIFIED_ICON_XPATH,
    TEMPERING_ICON_XPATH,
)
from src.importing.d4builds.extraction import (
    _corrections,
    _extract_seal_charm_filters,
    _get_weapon_paperdoll_icons,
    _get_weapon_type_from_paperdoll_tooltip,
)
from src.importing.d4builds.metadata import (
    BuildPage,
    D4BuildsError,
    first_text,
    legendary_aspects,
    unique_names_by_slot,
)
from src.importing.d4builds.paragon import extract_d4builds_paragon_steps
from src.importing.filters import (
    create_item_affix_pool,
    fix_offhand_type,
    fix_weapon_type,
    match_to_enum,
    update_mingreateraffixcount,
    weapon_slot_name_hint,
)
from src.importing.pipeline import Variant
from src.item import Affix, AffixType
from src.perception import clean_str, closest_match
from src.profiles import AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.contracts import ImportRequest


LOGGER = logging.getLogger(__name__)


def extract_variant(page: BuildPage, driver: WebDriver, request: ImportRequest) -> Variant:
    if not (items := page.data.xpath(BUILD_OVERVIEW_XPATH)):
        message = "No items found"
        LOGGER.error(message)
        raise D4BuildsError(message)

    unique_names = unique_names_by_slot(page.data)
    weapon_paperdoll_icons = _get_weapon_paperdoll_icons(driver)
    charm_filters, seal_filters = _extract_seal_charm_filters(driver, request.options.require_greater_affixes)
    result = Variant(
        name=page.variant_name,
        charm_filters=charm_filters,
        seal_filters=seal_filters,
        aspect_upgrade_filters=legendary_aspects(page.data),
    )
    for item in items[0]:
        item_filter = ItemFilterModel()
        if not (slot := item.xpath(ITEM_SLOT_XPATH)[1].tail):
            LOGGER.error("No item_type found")
            continue
        if slot not in unique_names:
            LOGGER.warning(f"Empty slots are not supported. Skipping: {slot}")
            continue

        stats = item.xpath(ITEM_STATS_XPATH)
        if not stats:
            LOGGER.error(f"No stats found for {slot=}")
            continue

        item_type = None
        affixes = []

        unique_name = unique_names[slot]
        if unique_name is not None:
            try:
                item_filter.unique_aspect = [AspectUniqueFilterModel(name=unique_name)]
            except ValidationError:
                LOGGER.exception(
                    f"Unexpected error adding unique aspect for {unique_name}, please report a bug and include a link to the build you were trying to import."
                )
        is_weapon = "weapon" in slot.lower()
        for stat in stats:
            if stat.xpath(TEMPERING_ICON_XPATH) or stat.xpath(SANCTIFIED_ICON_XPATH):
                continue
            if "filled" not in stat.xpath("../..")[0].attrib["class"]:
                continue
            affix_name = first_text(stat, "./span")
            if not affix_name:
                LOGGER.warning(f"Slot {slot} is missing an affix, skipping import of that affix.")
                continue
            if is_weapon and (x := fix_weapon_type(input_str=affix_name)) is not None:
                item_type = x
                continue
            if (
                "offhand" in slot.lower()
                and (x := fix_offhand_type(input_str=affix_name, class_str=page.class_name)) is not None
            ):
                item_type = x
                if any(substring in affix_name.lower() for substring in ["focus", "offhand", "shield", "totem"]):
                    continue
            matched_name = closest_match(clean_str(_corrections(input_str=affix_name)), GameCatalog().affix_dict)
            if matched_name is None:
                LOGGER.error(f"Couldn't match {affix_name=}")
                continue
            affix_obj = Affix(name=matched_name)
            if request.options.import_greater_affixes and stat.xpath("../../../..")[0].xpath(GA_XPATH):
                affix_obj.type = AffixType.greater
            affixes.append(affix_obj)

        if not affixes and not item_filter.unique_aspect:
            continue

        item_type = item_type or match_to_enum(ItemType, re.sub(r"\d+", "", slot))
        if item_type is None and is_weapon and (icon := weapon_paperdoll_icons.get(slot)) is not None:
            item_type = _get_weapon_type_from_paperdoll_tooltip(driver=driver, icon=icon)

        if item_type is not None:
            item_filter.item_type = [item_type]
        elif is_weapon:
            LOGGER.warning(
                f"Couldn't find an item_type for weapon slot {slot}, defaulting to all weapon types instead."
            )
            item_filter.item_type = WEAPON_TYPES
        else:
            LOGGER.warning(f"Couldn't match item_type: {slot}. Please edit manually")

        if affixes:
            item_filter.affix_pool = create_item_affix_pool(affixes=affixes, unique_like=unique_name is not None)
            update_mingreateraffixcount(item_filter, request.options.require_greater_affixes)
        item_filter.min_power = 100
        result.affix_filters.append(item_filter)
        result.affix_filter_name_hints.append(weapon_slot_name_hint(item_filter, slot))

    # Opening the paragon tab hides the gear that the tooltips above are read from.
    result.paragon_steps = extract_d4builds_paragon_steps(driver, page.class_name)
    return result
