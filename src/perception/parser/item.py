import logging
from typing import cast

from src.game_data import (
    GameCatalog,
    ItemRarity,
    ItemType,
    SigilRules,
    is_armor,
    is_consumable,
    is_jewelry,
    is_non_sigil_mapping,
    is_seal_or_charm,
    is_sigil,
    is_socketable,
    is_weapon,
    keep_letters_and_spaces,
)
from src.item import Affix, AffixType, Aspect, Item, SeasonalAttribute
from src.perception.parser.details import (
    _REPLACE_COMPARE_RE,
    _get_affix_from_text,
    _get_affix_starting_location_from_tts_section,
    _get_aspect_from_name,
    _get_aspect_from_text,
    _get_aspect_or_set_from_tts_section,
    _get_item_rarity,
    _has_type_name,
    _is_known_affix_text,
)
from src.perception.text import correct_name, find_number

_AFFIX_STOP_MARKERS = (
    "empty socket",
    "requires level",
    "properties lost when equipped",
    "cannot salvage",
    "sell value",
    "rampage:",
    "feast:",
    "hunger:",
    "right mouse button",
    "left mouse button",
    "action button",
)
# Minimum affix count per rarity as (equipment, seal or charm); other rarities have four
_MIN_AFFIXES: dict[ItemRarity | None, tuple[int, int]] = {
    ItemRarity.Common: (0, 0),
    ItemRarity.Magic: (1, 1),
    ItemRarity.Rare: (3, 2),
    ItemRarity.Legendary: (4, 3),
    ItemRarity.Set: (2, 2),
    ItemRarity.Unique: (4, 2),
}
# Item types recognised from the metadata line alone, in priority order: (type, match prefix, extra names)
_PLAIN_ITEM_TYPES: tuple[tuple[ItemType, bool, tuple[str, ...]], ...] = (
    (ItemType.Material, False, ("summoning",)),
    (ItemType.Gem, False, ()),
    (ItemType.WhisperingWood, False, ()),
    (ItemType.Cosmetic, True, ()),
    (ItemType.LairBossKey, False, ("boss key",)),
)
# Consumable item types matched on the metadata line suffix, in priority order: (type, extra names)
_CONSUMABLE_ITEM_TYPES: tuple[tuple[ItemType, tuple[str, ...]], ...] = (
    (ItemType.Elixir, ()),
    (ItemType.Incense, ()),
    (ItemType.TemperManual, ()),
    (ItemType.Consumable, ("scroll",)),
)
_TERMINAL_ITEM_TYPES = (ItemType.Material, ItemType.Tribute, ItemType.Cache, ItemType.LairBossKey)
LOGGER = logging.getLogger(__name__)


def _get_affix_counts(tts_section: list[str], item: Item, start: int) -> tuple[int, int]:
    inherent_num = 0
    affixes_num = _MIN_AFFIXES.get(item.rarity, (4, 4))[is_seal_or_charm(item.item_type)]

    if item.item_type == ItemType.HoradricSeal and start < len(tts_section):
        inherent_num = int(_is_charm_slot_unlock(tts_section[start]))

    if item.rarity in [ItemRarity.Unique, ItemRarity.Mythic] and item.name is not None:
        inherent_num = cast("dict[str, int]", GameCatalog().aspect_unique_dict[item.name])["num_inherents"]

    # A rare can have a fourth affix. A socketed gem can look like that extra affix.
    next_line_index = start + inherent_num + affixes_num
    if (
        item.rarity in [ItemRarity.Magic, ItemRarity.Rare]
        and next_line_index < len(tts_section)
        and not tts_section[next_line_index].lower().startswith(_AFFIX_STOP_MARKERS)
    ):
        affixes_num += 1
    elif item.rarity == ItemRarity.Legendary and tts_section[next_line_index - 1].lower().startswith("imprinted:"):
        # Additionally, if someone imprinted a 3 affix rare we'd think it was a legendary so we need to catch those here
        affixes_num = 3
    elif item.rarity in [ItemRarity.Legendary, ItemRarity.Unique, ItemRarity.Mythic]:
        while (
            next_line_index < len(tts_section)
            and _is_known_affix_text(tts_section[next_line_index], item.item_type)
            and not tts_section[next_line_index].lower().startswith(_AFFIX_STOP_MARKERS)
        ):
            affixes_num += 1
            next_line_index += 1

    if item.seasonal_attribute == SeasonalAttribute.bloodied:
        affixes_num += 1

    return inherent_num, affixes_num


def _assign_aspect_or_set(item: Item, text: str) -> None:
    if text == "" or item.name is None:
        return
    if item.rarity == ItemRarity.Mythic:
        item.aspect = Aspect(name=item.name, text=text, value=find_number(text))
    elif item.rarity == ItemRarity.Unique:
        item.aspect = _get_aspect_from_text(text, item.name)
    elif item.rarity == ItemRarity.Set:
        item.set = text
    else:
        item.aspect = _get_aspect_from_name(text, item.name)


def _add_affixes_from_tts(tts_section: list[str], item: Item) -> Item:
    start = _get_affix_starting_location_from_tts_section(tts_section, item)
    inherent_num, affixes_num = _get_affix_counts(tts_section, item, start)
    lines = tts_section[start : start + inherent_num + affixes_num]
    affixes = [_get_affix_from_text(line, item.item_type) for line in lines]
    item.inherent, item.affixes = affixes[:inherent_num], affixes[inherent_num:]
    for affix in item.inherent:
        affix.type = AffixType.inherent
    _assign_aspect_or_set(item, _get_aspect_or_set_from_tts_section(tts_section, item, start + len(lines)))
    return item


def _is_charm_slot_unlock(text: str) -> bool:
    normalized = text.lower()
    return normalized.startswith("unlocks ") and "charm slot" in normalized


def _add_sigil_affixes_from_tts(tts_section: list[str], item: Item) -> Item:
    name_index = (
        3 if item.item_type == ItemType.EscalationSigil or item.seasonal_attribute == SeasonalAttribute.bloodied else 2
    )
    item.name = correct_name(tts_section[name_index].split(" in ")[0])

    header = next((i for i, s in enumerate(tts_section) if "AFFIXES" in s), 0)
    # Index 0 is always the sigil name, so a match there is bogus; fall back to fixed positions instead.
    if header == 0:
        msg = f"Could not find string AFFIXES in TTS provided by Diablo. Sigil filtering may be unstable, please open a bug with this info: {tts_section}"
        LOGGER.error(msg)
        header = 3
    item.affixes = [
        Affix(name=correct_name(keep_letters_and_spaces(tts_section[index]))) for index in (header + 1, header + 3)
    ]
    item.rarity = SigilRules.default().for_item(item).rarity
    return item


def _create_base_item_from_tts(tts_item: list[str]) -> Item | None:
    title, metadata = tts_item[0], tts_item[1]
    lowered = metadata.lower()
    item = Item(original_name=title)
    if _has_type_name(metadata, ItemType.Compass):
        item.rarity, item.item_type = ItemRarity.Common, ItemType.Compass
        return item
    if _has_type_name(title, ItemType.Sigil, prefix=True) or "NIGHTMARE SIGIL" in title.upper():
        if "Nightmare Sigil is used" in title:  # This is actually the crafting screen
            return None
        if "bloodied" in lowered:
            item.seasonal_attribute = SeasonalAttribute.bloodied
        item.item_type = ItemType.Sigil
        return item
    if _has_type_name(title, ItemType.EscalationSigil, prefix=True):
        item.item_type = ItemType.EscalationSigil
        return item
    rarity_text, _, descriptor = metadata.partition(" ")
    tribute_names = GameCatalog().item_type_names(ItemType.Tribute)
    if _has_type_name(descriptor, ItemType.Tribute) or any(
        part.strip().casefold() in tribute_names for part in descriptor.split(" ") if descriptor
    ):
        item.item_type = ItemType.Tribute
        item.rarity = _get_item_rarity(rarity_text)
        item.name = correct_name(descriptor)
        return item
    if title.startswith("WHISPERING KEY"):
        item.item_type = ItemType.Consumable
        return item
    for item_type, prefix, extra in _PLAIN_ITEM_TYPES:
        if _has_type_name(metadata, item_type, prefix=prefix, extra=extra):
            item.item_type = item_type
            return item
    if "rune of" in lowered:
        item.item_type, item.rarity = ItemType.Rune, _get_item_rarity(lowered.split(" rune of ")[0])
        return item
    item.is_in_shop = any("Cost : " in value or "Cost:" in value for value in tts_item)
    if _has_type_name(metadata, ItemType.Cache):
        item.item_type = ItemType.Cache
        return item
    for item_type, extra in _CONSUMABLE_ITEM_TYPES:
        if _has_type_name(metadata, item_type, extra=extra):
            item.item_type, item.rarity = item_type, _get_item_rarity(rarity_text)
            return item
    if "bloodied" in lowered:
        item.seasonal_attribute = SeasonalAttribute.bloodied
    item.is_ancestral = "ancestral" in lowered

    # Variable item names shift the sanctified marker across several lines.
    if any("sanctified" in tts_item[i].lower() for i in range(3, min(7, len(tts_item)))):
        item.seasonal_attribute = SeasonalAttribute.sanctified

    description = _REPLACE_COMPARE_RE.sub("", lowered.replace("ancestral", "").replace("bloodied", "")).strip()
    words = description.split(" ")
    item.rarity = _get_item_rarity(words[0])
    # Mythic items read "Mythic Helm" or "Mythic Unique Helm" while common ones start with their type.
    type_index = 0 if item.rarity == ItemRarity.Common else 1
    type_text = " ".join(words[type_index:])
    if item.rarity == ItemRarity.Mythic:
        type_text = type_text.removeprefix("unique ")
    item.item_type = GameCatalog().item_type_from_text(type_text)
    name = correct_name(title)
    item.name = GameCatalog().bad_tts_uniques.get(name, name)
    for line in tts_item:
        if "item power" in line.lower():
            item_power = find_number(line)
            if item_power is None:
                return None
            item.power = int(item_power)
            break
    return item


def _has_no_affixes(item: Item) -> bool:
    return (
        item.seasonal_attribute == SeasonalAttribute.sanctified
        or is_consumable(item.item_type)
        or is_non_sigil_mapping(item.item_type)
        or is_socketable(item.item_type)
        or item.item_type in _TERMINAL_ITEM_TYPES
    )


def _is_supported_equipment(item: Item) -> bool:
    return (
        is_armor(item.item_type)
        or is_jewelry(item.item_type)
        or is_weapon(item.item_type)
        or is_seal_or_charm(item.item_type)
    )


def parse_item_text(lines: list[str]) -> Item | None:
    if not lines or (item := _create_base_item_from_tts(lines)) is None:
        return None
    if is_sigil(item.item_type):
        return _add_sigil_affixes_from_tts(lines, item)
    if item.item_type == ItemType.Cosmetic:
        item.cosmetic_upgrade = True
        return item
    if _has_no_affixes(item):
        return item
    if not _is_supported_equipment(item) or (item.rarity == ItemRarity.Mythic and item.is_in_shop):
        return None
    if item.rarity in {ItemRarity.Unique, ItemRarity.Mythic} and item.name not in GameCatalog().aspect_unique_dict:
        msg = (
            f"Unrecognized unique {item.name}. This most likely means the name of it reported "
            f"from Diablo 4 is wrong. Please report a bug with this message. TTS: {lines}"
        )
        raise IndexError(msg)
    text = "\n".join(lines).lower()
    item.codex_upgrade = "upgrades an aspect in the codex of power" in text or "unlocks new aspect" in text
    item.cosmetic_upgrade = "unlocks new look on salvage" in text
    return _add_affixes_from_tts(lines, item)
