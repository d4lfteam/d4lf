import logging
import re

from src.game_data import GameCatalog, ItemRarity, ItemType, SigilRules, is_seal_or_charm
from src.item import Affix, AffixType, Aspect, Item, SeasonalAttribute
from src.perception.text import correct_name, find_number, keep_letters_and_spaces

_AFFIX_RE = re.compile(
    r"(?P<affixvalue1>[0-9]+)[^0-9]+\[(?P<minvalue1>[0-9]+) - (?P<maxvalue1>[0-9]+)]|"
    r"(?P<affixvalue2>[0-9]+\.[0-9]+).+?\[(?P<minvalue2>[0-9]+\.[0-9]+) - (?P<maxvalue2>[0-9]+\.[0-9]+)]|"
    r"(?P<affixvalue3>[.0-9]+)[^0-9]+\[(?P<onlyvalue>[.0-9]+)]|"
    r".?![^\[\]]*[\[\]](?P<affixvalue4>\d+.?:\.\d+?)(?P<greateraffix1>[ ]*)|"
    r"(?P<greateraffix2>[0-9]+[.0-9]*)(?![^\[]*\[).*",
    re.DOTALL,
)

_ASPECT_RE = re.compile(
    r"(?P<affixvalue>[0-9]+[.]?[0-9]*)[^0-9]+\[(?P<minvalue>[0-9]+[.]?[0-9]*)"
    r" - (?P<maxvalue>[0-9]+[.]?[0-9]*)]"
)

_FOR_SECONDS_RE = re.compile(r"for (?P<forsecondsvalue>\d+(?:\.\d+)?) Seconds")

_REPLACE_COMPARE_RE = re.compile(r"\(.*\)")

_AFFIX_REPLACEMENTS = ["%", "+", ",", "[+]", "[x]", "per 5 Seconds"]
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
LOGGER = logging.getLogger(__name__)


# Returns a tuple with the number of affixes.  It's in the format (inherent_num, affixes_num)
def _get_affix_counts(tts_section: list[str], item: Item, start: int) -> tuple[int, int]:
    inherent_num = 0
    # We assume these objects have the minimum number of affixes and then try to determine if they have more.
    affixes_num = _MIN_AFFIXES.get(item.rarity, (4, 4))[is_seal_or_charm(item.item_type)]

    if item.item_type == ItemType.HoradricSeal and start < len(tts_section):
        inherent_num = int(_is_charm_slot_unlock(tts_section[start]))

    if item.rarity in [ItemRarity.Unique, ItemRarity.Mythic] and item.name is not None:
        # Uniques can have variable amounts of inherents.
        unique_data = GameCatalog().aspect_unique_dict.get(item.name)
        if isinstance(unique_data, dict) and isinstance(inherent_value := unique_data.get("num_inherents"), int):
            inherent_num = inherent_value

    # Rares have either 3 or 4 affixes so we have to do special handling to figure out where exactly the affixes end.
    # This will also grab up slotted gems but we really don't have much choice
    next_line_index = start + inherent_num + affixes_num
    if (
        item.rarity in [ItemRarity.Magic, ItemRarity.Rare]
        and next_line_index < len(tts_section)
        and not any(tts_section[next_line_index].lower().startswith(x) for x in _AFFIX_STOP_MARKERS)
    ):
        affixes_num = affixes_num + 1
    elif item.rarity == ItemRarity.Legendary and tts_section[start + inherent_num + affixes_num - 1].lower().startswith(
        "imprinted:"
    ):
        # Additionally, if someone imprinted a 3 affix rare we'd think it was a legendary so we need to catch those here
        affixes_num = 3
    elif item.rarity in [ItemRarity.Legendary, ItemRarity.Unique, ItemRarity.Mythic]:
        while (
            next_line_index < len(tts_section)
            and _is_known_affix_text(tts_section[next_line_index], item.item_type)
            and not any(tts_section[next_line_index].lower().startswith(x) for x in _AFFIX_STOP_MARKERS)
        ):
            affixes_num += 1
            next_line_index += 1

    if item.seasonal_attribute == SeasonalAttribute.bloodied:
        affixes_num = affixes_num + 1

    return inherent_num, affixes_num


def _compute_affix_layout(tts_section: list[str], item: Item) -> tuple[int, int, list[str], str | None]:
    """Compute where affixes start/end and what (if any) aspect/set text follows them.

    Returns (inherent_num, affixes_num, affixes, aspect_or_set_text).
    """
    starting_index = _get_affix_starting_location_from_tts_section(tts_section, item)
    inherent_num, affixes_num = _get_affix_counts(tts_section, item, starting_index)
    affixes: list[str] = _get_affixes_from_tts_section(tts_section, starting_index, inherent_num + affixes_num)
    aspect_or_set_text: str | None = _get_aspect_or_set_from_tts_section(
        tts_section, item, starting_index, len(affixes)
    )
    return inherent_num, affixes_num, affixes, aspect_or_set_text


def _assign_aspect_or_set(item: Item, aspect_or_set_text: str | None) -> None:
    if aspect_or_set_text is None or aspect_or_set_text == "" or item.name is None:
        return
    if item.rarity == ItemRarity.Mythic:
        item.aspect = Aspect(name=item.name, text=aspect_or_set_text, value=find_number(aspect_or_set_text))
    elif item.rarity == ItemRarity.Unique:
        item.aspect = _get_aspect_from_text(aspect_or_set_text, item.name)
    elif item.rarity == ItemRarity.Set:
        item.set = aspect_or_set_text
    else:
        item.aspect = _get_aspect_from_name(aspect_or_set_text, item.name)


def _add_affixes_from_tts(tts_section: list[str], item: Item) -> Item:
    inherent_num, affixes_num, affixes, aspect_or_set_text = _compute_affix_layout(tts_section, item)
    for i, affix_text in enumerate(affixes):
        if i < inherent_num:
            affix = _get_affix_from_text(affix_text, item.item_type)
            affix.type = AffixType.inherent
            item.inherent.append(affix)
        elif i < inherent_num + affixes_num:
            affix = _get_affix_from_text(affix_text, item.item_type)
            item.affixes.append(affix)

    _assign_aspect_or_set(item, aspect_or_set_text)
    return item


def _is_charm_slot_unlock(text: str) -> bool:
    normalized = text.lower()
    return normalized.startswith("unlocks ") and "charm slot" in normalized


def _add_sigil_affixes_from_tts(tts_section: list[str], item: Item) -> Item:
    name_index = (
        3 if item.item_type == ItemType.EscalationSigil or item.seasonal_attribute == SeasonalAttribute.bloodied else 2
    )
    name = tts_section[name_index].split(" in ")[0]
    item.name = correct_name(name)

    start = next((i for i, s in enumerate(tts_section) if "AFFIXES" in s), None)
    # Index 0 is always the sigil name, so a match there is bogus; fall back to fixed positions instead.
    if start is not None and start > 0:
        first_affix_index = start + 1
        second_affix_index = start + 3
    else:
        msg = f"Could not find string AFFIXES in TTS provided by Diablo. Sigil filtering may be unstable, please open a bug with this info: {tts_section}"
        LOGGER.error(msg)
        first_affix_index = 4
        second_affix_index = 6

    affixes = [tts_section[first_affix_index], tts_section[second_affix_index]]

    for affix_name in affixes:
        normalized_name = correct_name(keep_letters_and_spaces(affix_name))
        if normalized_name is None:
            normalized_name = ""
        affix = Affix(name=normalized_name)
        affix.type = AffixType.normal
        item.affixes.append(affix)

    item.rarity = SigilRules.default().for_item(item).rarity

    return item


def _create_base_item_from_tts(tts_item: list[str]) -> Item | None:
    title, metadata = tts_item[0], tts_item[1]
    item = Item(original_name=title)
    if _has_type_name(metadata, ItemType.Compass):
        item.rarity, item.item_type = ItemRarity.Common, ItemType.Compass
        return item
    if _has_type_name(title, ItemType.Sigil, prefix=True) or "NIGHTMARE SIGIL" in title.upper():
        if "Nightmare Sigil is used" in title:  # This is actually the crafting screen
            return None
        if "bloodied" in metadata.lower():
            item.seasonal_attribute = SeasonalAttribute.bloodied
        item.item_type = ItemType.Sigil
        return item
    if _has_type_name(title, ItemType.EscalationSigil, prefix=True):
        item.item_type = ItemType.EscalationSigil
        return item
    rarity_text, _, descriptor = metadata.partition(" ")
    tribute_names = _item_type_names(ItemType.Tribute)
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
    if "rune of" in metadata.lower():
        item.item_type, item.rarity = ItemType.Rune, _get_item_rarity(metadata.lower().split(" rune of ")[0])
        return item
    item.is_in_shop = any("Cost : " in value or "Cost:" in value for value in tts_item)
    if _has_type_name(metadata, ItemType.Cache):
        item.item_type = ItemType.Cache
        return item
    for item_type, extra in _CONSUMABLE_ITEM_TYPES:
        if _has_type_name(metadata, item_type, extra=extra):
            item.item_type, item.rarity = item_type, _get_item_rarity(rarity_text)
            return item
    if "bloodied" in metadata.lower():
        item.seasonal_attribute = SeasonalAttribute.bloodied
    item.is_ancestral = "ancestral" in metadata.lower()

    # Check lines 3-6 instead of just line 4 (handles variable name lengths and gives us flexibility to search for the sanctified marker)
    if any("sanctified" in tts_item[i].lower() for i in range(3, min(7, len(tts_item)))):
        item.seasonal_attribute = SeasonalAttribute.sanctified

    search_string = metadata.lower().replace("ancestral", "").replace("bloodied", "").strip()
    search_string = _REPLACE_COMPARE_RE.sub("", search_string).strip()
    search_string_split = search_string.split(" ")
    item.rarity = _get_item_rarity(search_string_split[0])
    starting_item_type_index = 1
    if item.rarity == ItemRarity.Mythic:
        starting_item_type_index = 2
    elif item.rarity == ItemRarity.Common:
        starting_item_type_index = 0
    item.item_type = _get_item_type(" ".join(search_string_split[starting_item_type_index:]))
    item.name = correct_name(title)
    if item.name in GameCatalog().bad_tts_uniques:
        item.name = GameCatalog().bad_tts_uniques[item.name]
    for line in tts_item:
        if "item power" in line.lower():
            item_power = find_number(line)
            if item_power is None:
                return None
            item.power = int(item_power)
            break
    return item


from src.perception.parser.details import (  # ruff:ignore[E402]
    _get_affix_from_text,
    _get_affix_starting_location_from_tts_section,
    _get_affixes_from_tts_section,
    _get_aspect_from_name,
    _get_aspect_from_text,
    _get_aspect_or_set_from_tts_section,
    _get_item_rarity,
    _get_item_type,
    _has_type_name,
    _is_known_affix_text,
    _item_type_names,
)
