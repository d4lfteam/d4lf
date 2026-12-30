import re
from typing import TYPE_CHECKING

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing.conversion import as_string_keyed_mapping as _as_mapping
from src.importing.conversion import as_string_keyed_mapping_list as _as_mapping_list
from src.importing.conversion import as_text as _as_text
from src.importing.filters import (
    create_charm_filter,
    create_item_affix_pool,
    create_seal_filter,
    fix_offhand_type,
    fix_weapon_type,
    match_to_enum,
    update_mingreateraffixcount,
    weapon_slot_name_hint,
)
from src.importing.mobalytics.extraction import (
    LOGGER,
    MobalyticsError,
    _convert_raw_to_affixes,
    _extract_mobalytics_charm_set_name,
    _get_legendary_aspect,
    _get_weapon_type_from_slot_tooltip,
    _humanize_mobalytics_slot,
)
from src.importing.pipeline import Variant
from src.perception import correct_name
from src.profiles import AffixFilterCountModel, AffixFilterModel, AspectUniqueFilterModel, ItemFilterModel

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.contracts import ImportOptions
    from src.type_aliases import JsonValue


def build_variant(
    items: Sequence[Mapping[str, JsonValue]], class_name: str, options: ImportOptions, driver: WebDriver
) -> Variant:
    result = Variant()
    guessed_set_name = None
    # Charms come first because they decide the set that seal affixes are matched against.
    for item in sorted(items, key=lambda value: _as_mapping(value.get("gameEntity")).get("type") != "charms"):
        entity = _as_mapping(item.get("gameEntity"))
        entity_type = _as_text(entity.get("type"))
        if entity_type not in ["aspects", "uniqueItems", "charms", "seals", "items"]:
            continue
        item_name = (_as_text(_as_mapping(entity.get("entity")).get("title")) or _as_text(entity.get("title"))).strip()
        slot_type = _as_text(item.get("gameSlotSlug")).strip()
        if not item_name:
            LOGGER.warning(f"Skipping {slot_type or '(unknown slot)'} ({entity_type}) because it has no title.")
            continue
        if not slot_type:
            msg = f"No slot type found for {item_name}"
            raise MobalyticsError(msg)
        is_unique = entity_type == "uniqueItems"
        title_weapon_type = None
        if (
            is_unique
            and (name_and_type := re.fullmatch(r"(.+?)\s+\(([^()]*)\)", item_name))
            and (title_weapon_type := fix_weapon_type(name_and_type[2]))
        ):
            item_name = name_and_type[1]
        modifiers = _as_mapping(entity.get("modifiers"))
        raw_affixes = [
            affix for key in ("gearStats", "sealStats", "charmStats") for affix in _as_mapping_list(modifiers.get(key))
        ]
        raw_inherents = _as_mapping_list(modifiers.get("implicitStats"))
        item_filter = ItemFilterModel()
        if is_unique:
            try:
                item_filter.unique_aspect = [AspectUniqueFilterModel(name=item_name)]
            except ValueError:
                LOGGER.exception(f"Unexpected error adding unique aspect for {item_name}, please report a bug.")
        if legendary_aspect := _get_legendary_aspect(item_name):
            result.aspect_upgrade_filters.append(legendary_aspect)
        if (
            entity_type not in ["charms", "seals"]
            and not raw_affixes
            and not raw_inherents
            and not item_filter.unique_aspect
        ):
            LOGGER.warning(f"Skipping {slot_type} because it had no stats provided.")
            continue
        item_type = _resolve_item_type(raw_inherents, slot_type, class_name) or title_weapon_type
        if item_type:
            raw_inherents.clear()
        is_weapon = "weapon" in slot_type
        if "seal" in slot_type.lower():
            item_type = ItemType.HoradricSeal
        elif "charm" in slot_type.lower():
            item_type = ItemType.Charm
        elif item_type is None:
            item_type = match_to_enum(ItemType, re.sub(r"\d+", "", slot_type))
        if item_type is None and is_weapon:
            item_type = _get_weapon_type_from_slot_tooltip(driver, slot_type)
        affixes = _convert_raw_to_affixes(raw_affixes, options.import_greater_affixes, item_type, guessed_set_name)
        if item_type in [ItemType.HoradricSeal, ItemType.Charm]:
            unique_name = name if (name := correct_name(item_name)) in GameCatalog().aspect_unique_dict else None
            set_name = _extract_mobalytics_charm_set_name(item) if item_type == ItemType.Charm else None
            if not affixes and unique_name is None and set_name is None:
                LOGGER.warning(f"Skipping {item_name} because it had no supported affixes, unique aspect, or set name.")
            elif item_type == ItemType.Charm:
                result.charm_filters.append(
                    create_charm_filter(affixes, options.require_greater_affixes, unique_name, set_name)
                )
                guessed_set_name = guessed_set_name or set_name
            else:
                result.seal_filters.append(create_seal_filter(affixes, options.require_greater_affixes, unique_name))
            continue
        if item_type is not None:
            item_filter.item_type = [item_type]
        elif is_weapon:
            LOGGER.warning(
                f"Couldn't find an item_type for weapon slot {slot_type}, defaulting to all weapon types instead."
            )
            item_filter.item_type = WEAPON_TYPES
        else:
            LOGGER.warning(f"Couldn't match item_type: {slot_type}. Please edit manually")
        if affixes:
            affixes = sorted(affixes, key=lambda affix: (affix.name, affix.type.value))
            item_filter.affix_pool = create_item_affix_pool(affixes=affixes, unique_like=is_unique)
            update_mingreateraffixcount(item_filter, options.require_greater_affixes)
        item_filter.min_power = 100
        if inherents := _convert_raw_to_affixes(raw_inherents, item_type=item_type):
            names = sorted(affix.name for affix in inherents)
            item_filter.inherent_pool = [AffixFilterCountModel(count=[AffixFilterModel(name=name) for name in names])]
        result.affix_filters.append(item_filter)
        result.affix_filter_name_hints.append(weapon_slot_name_hint(item_filter, _humanize_mobalytics_slot(slot_type)))
    return result


def _resolve_item_type(
    raw_inherents: Sequence[Mapping[str, JsonValue]], slot_type: str, class_name: str
) -> ItemType | None:
    is_weapon = "weapon" in slot_type
    for inherent in raw_inherents:
        inherent_id = str(inherent.get("id", ""))
        potential_item_type = " ".join(inherent_id.split("-")[:2]).lower()
        if is_weapon and (item_type := fix_weapon_type(input_str=potential_item_type)) is not None:
            return item_type
        if (
            "offhand" in slot_type
            and (item_type := fix_offhand_type(input_str=inherent_id.replace("-", " "), class_str=class_name))
            is not None
        ):
            return item_type
    if "offhand" in slot_type:
        return fix_offhand_type("", class_name)
    return None
