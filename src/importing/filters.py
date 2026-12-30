import logging
from enum import Enum
from functools import cache
from itertools import zip_longest
from typing import TYPE_CHECKING, cast

import rapidfuzz

from src.game_data import WEAPON_TYPES, GameCatalog, ItemRarity, ItemType
from src.item import Affix, AffixType
from src.perception import closest_match, correct_name
from src.profiles import (
    MAX_GREATER_AFFIX_COUNT,
    AffixFilterCountModel,
    AffixFilterModel,
    AspectUniqueFilterModel,
    CharmFilterModel,
    ItemFilterModel,
    SealFilterModel,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


LOGGER = logging.getLogger(__name__)
GLOBAL_AFFIX_MAX_EDIT_DISTANCE = 2
SET_AFFIX_MIN_TOKEN_SET_RATIO = 50


def fix_weapon_type(input_str: str) -> ItemType | None:
    input_str = input_str.lower()
    weapon_types = {
        "1h axe": ItemType.Axe,
        "1h mace": ItemType.Mace,
        "1h sword": ItemType.Sword,
        "2h axe": ItemType.Axe2H,
        "2h mace": ItemType.Mace2H,
        "2h scythe": ItemType.Scythe2H,
        "2h sword": ItemType.Sword2H,
        "crossbow": ItemType.Crossbow2H,
        "bow": ItemType.Bow,
        "dagger": ItemType.Dagger,
        "flail": ItemType.Flail,
        "glaive": ItemType.Glaive,
        "polearm": ItemType.Polearm,
        "quarterstaff": ItemType.Quarterstaff,
        "scythe": ItemType.Scythe,
        "staff": ItemType.Staff,
        "wand": ItemType.Wand,
    }
    for name, item_type in weapon_types.items():
        if name in input_str:
            return item_type
    return None


def fix_offhand_type(input_str: str, class_str: str) -> ItemType | None:
    input_str, class_str = input_str.lower(), class_str.lower()
    if "sorc" in class_str or "warlock" in class_str:
        return ItemType.Focus
    if "druid" in class_str:
        return ItemType.OffHandTotem
    if "paladin" in class_str:
        return ItemType.Shield
    if "necro" in class_str:
        if "focus" in input_str:
            return ItemType.Focus
        if "shield" in input_str:
            return ItemType.Shield
    return None


PLAYER_CLASSES = ["barbarian", "druid", "necromancer", "rogue", "sorcerer", "spiritborn", "paladin", "warlock"]


def get_class_name(input_str: str) -> str:
    for class_name in PLAYER_CLASSES:
        if class_name in input_str.lower():
            return class_name.title()
    LOGGER.error(f"Couldn't match class name {input_str=}")
    return "Unknown"


def aspect_upgrade_name(name: str) -> str:
    return correct_name(name.lower().replace("aspect", "").strip())


def update_mingreateraffixcount(item_filter: ItemFilterModel, require_gas: bool) -> None:
    wanted = sum(affix.want_greater for affix in item_filter.affix_pool[0].count)
    item_filter.min_greater_affix_count = _required_greater_affixes(wanted) if require_gas else 0


def _required_greater_affixes(wanted: int) -> int:
    # Crafting can add a fifth greater affix, but no dropped item has more than four.
    if wanted > MAX_GREATER_AFFIX_COUNT:
        LOGGER.warning(
            "The build wants %s greater affixes on one item. Dropped items have at most %s, so any %s of them are required.",
            wanted,
            MAX_GREATER_AFFIX_COUNT,
            MAX_GREATER_AFFIX_COUNT,
        )
    return min(wanted, MAX_GREATER_AFFIX_COUNT)


def affix_dict_for_item_type(item_type: ItemType | None) -> dict[str, str]:
    if item_type == ItemType.HoradricSeal:
        return GameCatalog().seal_affix_dict
    if item_type == ItemType.Charm:
        return GameCatalog().charm_affix_dict
    return GameCatalog().affix_dict


def match_affix_name(stat_clean: str, item_type: ItemType | None, guessed_set_name: str | None = None) -> str | None:
    affix_dict = affix_dict_for_item_type(item_type)
    best_global_key = closest_match(stat_clean, affix_dict)
    if item_type != ItemType.HoradricSeal or guessed_set_name is None:
        return best_global_key
    if (
        best_global_key is not None
        and best_global_key != "damage"
        and rapidfuzz.distance.Levenshtein.distance(stat_clean, affix_dict[best_global_key])
        <= GLOBAL_AFFIX_MAX_EDIT_DISTANCE
        and not any(best_global_key.startswith(f"{set_name}_") for set_name in GameCatalog().set_list)
    ):
        return best_global_key
    set_affixes = {key: value for key, value in affix_dict.items() if key.startswith(f"{guessed_set_name}_")}
    set_match = closest_match(stat_clean, set_affixes)
    if (
        set_match is not None
        and rapidfuzz.fuzz.token_set_ratio(stat_clean, affix_dict[set_match]) >= SET_AFFIX_MIN_TOKEN_SET_RATIO
    ):
        return set_match
    return best_global_key


def is_unique_like_rarity(rarity: ItemRarity | str | None) -> bool:
    return rarity in {ItemRarity.Unique, ItemRarity.Mythic, "unique", "mythic"}


def create_item_affix_pool(affixes: list[Affix], unique_like: bool) -> list[AffixFilterCountModel]:
    if not affixes:
        return []
    return [
        AffixFilterCountModel(
            count=[AffixFilterModel(name=a.name, want_greater=a.type == AffixType.greater) for a in affixes],
            min_count=1 if unique_like else min(3, len(affixes)),
        )
    ]


def create_charm_filter(
    affixes: list[Affix], require_gas: bool, unique_name: str | None = None, set_name: str | None = None
) -> CharmFilterModel:
    return _fill_seal_charm_filter(
        CharmFilterModel(set=[set_name] if set_name is not None else []), affixes, require_gas, unique_name
    )


def create_seal_filter(affixes: list[Affix], require_gas: bool, unique_name: str | None = None) -> SealFilterModel:
    return _fill_seal_charm_filter(SealFilterModel(), affixes, require_gas, unique_name)


def _fill_seal_charm_filter[FilterModelT: (CharmFilterModel, SealFilterModel)](
    result: FilterModelT, affixes: list[Affix], require_gas: bool, unique_name: str | None
) -> FilterModelT:
    result.affix_pool = create_item_affix_pool(affixes, unique_like=True)
    result.unique_aspect = [AspectUniqueFilterModel(name=unique_name)] if unique_name is not None else []
    if require_gas:
        result.min_greater_affix_count = _required_greater_affixes(sum(a.type == AffixType.greater for a in affixes))
    return result


def weapon_slot_name_hint(item_filter: ItemFilterModel, slot: str) -> str | None:
    return slot if item_filter.item_type == WEAPON_TYPES else None


def named_filters[FilterModelT: ItemFilterModel | CharmFilterModel | SealFilterModel](
    filters: Sequence[FilterModelT], name_hints: Sequence[str | None] = ()
) -> list[dict[str, FilterModelT]]:
    models: list[FilterModelT] = []
    base_names: list[str] = []
    counts: list[int] = []
    for model, hint in zip_longest(filters, name_hints):
        if model in models:
            counts[models.index(model)] += 1
            continue
        models.append(model)
        base_names.append(hint or _filter_name(model))
        counts.append(1)
    result: dict[str, FilterModelT] = {}
    for base_name, model, count in zip(base_names, models, counts, strict=True):
        quantity = f"(x{count})" if count > 1 else ""
        key = base_name + quantity
        suffix = 2
        while key in result:
            key = f"{base_name}{suffix}{quantity}"
            suffix += 1
        result[key] = model
    return [{key: result[key]} for key in sorted(result, key=str.casefold)]


def _filter_name(model: ItemFilterModel | CharmFilterModel | SealFilterModel) -> str:
    if isinstance(model, ItemFilterModel):
        return model.item_type[0].name if model.item_type else "Item"
    return "Charm" if isinstance(model, CharmFilterModel) else "HoradricSeal"


def _enum_key(value: str) -> str:
    return value.casefold().replace(" ", "").replace("-", "")


@cache
def _enum_members[E: Enum](enum_class: type[E], check_keys: bool) -> dict[str, E]:
    result = {}
    for member in enum_class:
        result.setdefault(_enum_key(str(member.value)), member)
        if check_keys:
            result.setdefault(_enum_key(member.name), member)
    return result


def match_to_enum[E: Enum](enum_class: type[E], target_string: str, check_keys: bool = False) -> E | None:
    members = cast("dict[str, E]", _enum_members(enum_class, check_keys))
    return members.get(_enum_key(target_string))
