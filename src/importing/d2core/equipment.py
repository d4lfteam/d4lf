from typing import TYPE_CHECKING

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing.d2core.catalog import build_affixes
from src.importing.d2core.errors import EQUIPMENT_JOIN, OPTIONAL_ENTRY_JOIN
from src.importing.filters import (
    aspect_upgrade_name,
    create_item_affix_pool,
    fix_offhand_type,
    match_to_enum,
    update_mingreateraffixcount,
    weapon_slot_name_hint,
)
from src.importing.pipeline import Variant
from src.perception import correct_name
from src.profiles import AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from src.importing.contracts import ImportOptions
    from src.importing.d2core.catalog import Records, Warn
    from src.importing.d2core.planner import PlannerItem, PlannerVariant

SLOT_TYPES = {
    "0": ItemType.Helm,
    "1": ItemType.ChestArmor,
    "2": ItemType.Gloves,
    "3": ItemType.Legs,
    "4": ItemType.Boots,
    "8": ItemType.Amulet,
    "9": ItemType.Ring,
    "10": ItemType.Ring,
}
WEAPON_SLOTS = {"5", "6", "7"}
OFFHAND_SLOT = "12"


def normalize_equipment(
    planned: PlannerVariant,
    *,
    class_name: str,
    affixes: Records,
    uniques: Records,
    aspects: Records | None,
    options: ImportOptions,
    warn: Warn,
) -> Variant:
    variant = Variant(name=planned.name, paragon_build_name=planned.name)
    for slot, item in planned.gear.items():
        item_filter = _normalize_item(
            item, slot=slot, class_name=class_name, affixes=affixes, uniques=uniques, options=options, warn=warn
        )
        if item_filter is None:
            continue
        variant.affix_filters.append(item_filter)
        variant.affix_filter_name_hints.append(weapon_slot_name_hint(item_filter, slot))
        if aspects is not None and item.has_base_aspect:
            aspect = aspects.get(item.key)
            name = aspect_upgrade_name(aspect.name) if aspect is not None else ""
            if name in GameCatalog().aspect_list and name not in variant.aspect_upgrade_filters:
                variant.aspect_upgrade_filters.append(name)
            else:
                warn(OPTIONAL_ENTRY_JOIN, "aspect", item.key)
    return variant


def _normalize_item(
    item: PlannerItem,
    *,
    slot: str,
    class_name: str,
    affixes: Records,
    uniques: Records,
    options: ImportOptions,
    warn: Warn,
) -> ItemFilterModel | None:
    is_unique = item.type == "uniqueItem"
    item_type_name = item.item_type
    unique_name = ""
    if is_unique:
        unique = uniques.get(item.key)
        unique_name = correct_name(unique.name) if unique is not None else ""
        if unique is None or unique_name not in GameCatalog().aspect_unique_dict:
            warn(EQUIPMENT_JOIN, "equipment", item.key)
            return None
        # A Unique or Mythic payload can carry a display label in itemType, so use the catalog type.
        item_type_name = unique.item_type
    item_types = _item_types(item_type_name, slot, class_name)
    if not item_types:
        warn(EQUIPMENT_JOIN, "equipment", slot)
        return None
    item_filter = ItemFilterModel(item_type=item_types, min_power=100)
    if is_unique:
        item_filter.unique_aspect = [AspectUniqueFilterModel(name=unique_name)]
    item_affixes = build_affixes(
        item.mods,
        affixes,
        GameCatalog().affix_dict,
        options.import_greater_affixes,
        lambda key: warn(EQUIPMENT_JOIN, "equipment", key),
    )
    if item_affixes:
        item_filter.affix_pool = create_item_affix_pool(item_affixes, unique_like=is_unique)
        update_mingreateraffixcount(item_filter, options.require_greater_affixes)
    return item_filter


def _item_types(name: str, slot: str, class_name: str) -> list[ItemType]:
    if (item_type := match_to_enum(ItemType, name, check_keys=True)) is not None:
        return [item_type]
    if slot in WEAPON_SLOTS:
        return WEAPON_TYPES
    slot_type = fix_offhand_type(name, class_name) if slot == OFFHAND_SLOT else SLOT_TYPES.get(slot)
    return [slot_type] if slot_type is not None else []
