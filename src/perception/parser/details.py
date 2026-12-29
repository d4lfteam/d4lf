import logging
import re
from functools import lru_cache
from typing import TYPE_CHECKING

import rapidfuzz

from src.game_data import (
    GameCatalog,
    ItemRarity,
    ItemType,
    is_jewelry,
    is_seal_or_charm,
    is_weapon,
    keep_letters_and_spaces,
)
from src.item import Affix, AffixType, Aspect
from src.perception.text import correct_name

if TYPE_CHECKING:
    from src.item import Item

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

_AFFIX_REPLACEMENTS = ["%", "+", ",", "[x]", "per 5 Seconds"]

LOGGER = logging.getLogger(__name__)
_RARITIES = {rarity.value: rarity for rarity in ItemRarity}


def _get_affix_starting_location_from_tts_section(tts_section: list[str], item: Item) -> int:
    if is_seal_or_charm(item.item_type):
        index = _get_index_after_item_power(tts_section, fallback=4 if item.item_type == ItemType.HoradricSeal else 3)
        has_loadout_banner = index < len(tts_section) and "armory loadout" in tts_section[index].lower()
        return index + 1 if has_loadout_banner else index
    if is_weapon(item.item_type):
        return _get_index_of_armor_dps_or_all_resist(tts_section, "damage per second") + 3
    if is_jewelry(item.item_type):
        return _get_index_of_armor_dps_or_all_resist(tts_section, "all resist") + 1
    armor_index = _get_index_of_armor_dps_or_all_resist(tts_section, "armor")
    return armor_index + (3 if item.item_type == ItemType.Shield else 1)


def _get_index_of_armor_dps_or_all_resist(tts_section: list[str], indicator: str) -> int:
    for i, line in enumerate(tts_section):
        if indicator == keep_letters_and_spaces(_REPLACE_COMPARE_RE.sub("", line.lower())).strip():
            return i

    return 0


def _get_index_after_item_power(tts_section: list[str], fallback: int) -> int:
    # Seals and charms lack an affix anchor, so use Item Power even when an Armory banner shifts the lines.
    for i, line in enumerate(tts_section):
        if "item power" in line.lower():
            return i + 1

    LOGGER.warning(f"Could not find 'Item Power' line in TTS section, falling back to index {fallback}: {tts_section}")
    return fallback


def _get_aspect_or_set_from_tts_section(tts_section: list[str], item: Item, index: int) -> str:
    if item.item_type == ItemType.HoradricSeal and item.rarity == ItemRarity.Legendary:
        return ""
    if item.rarity in [ItemRarity.Mythic, ItemRarity.Unique, ItemRarity.Legendary]:
        return tts_section[index]
    if item.rarity == ItemRarity.Set:
        return next((name for line in tts_section[index:] if (name := _get_set_from_text(line)) is not None), "")
    return ""


def _get_set_from_text(set_text: str) -> str | None:
    set_name = correct_name(set_text)
    set_name = GameCatalog().bad_tts_uniques.get(set_name, set_name)
    return set_name if set_name in GameCatalog().set_list else None


def _get_affix_from_text(text: str, item_type: ItemType | None = None) -> Affix:
    result = Affix(text=text)

    text = _clean_value_text(text)

    # A duration like "for X Seconds" can otherwise be mistaken for a Greater Affix.
    for seconds in _FOR_SECONDS_RE.findall(text):
        text = text.replace(f"for {seconds} Seconds", "").replace(f"[{seconds}]", "")

    last = None
    for match in _AFFIX_RE.finditer(text):
        last = match
    if last is None and any(char.isdigit() for char in text):
        msg = f"Could not match affix text: {text}"
        raise Exception(msg)
    if last is not None:
        result.min_value = _as_float(last["minvalue1"] or last["minvalue2"] or last["onlyvalue"])
        result.max_value = _as_float(last["maxvalue1"] or last["maxvalue2"] or last["onlyvalue"])
        result.value = _as_float(
            last["affixvalue1"]
            or last["affixvalue2"]
            or last["affixvalue3"]
            or last["affixvalue4"]
            or last["greateraffix2"]
        )
        if last["greateraffix1"] is not None or last["greateraffix2"] is not None:
            result.type = AffixType.greater

    if "Charm Slot" in text:  # These are never greater even if they look like they are greater
        result.type = AffixType.normal

    label = keep_letters_and_spaces(_REPLACE_COMPARE_RE.sub("", result.text).strip())
    result.name = _match_affix_name(label, GameCatalog().affix_lookup(item_type).names)
    return result


@lru_cache(maxsize=2048)
def _match_affix_name(label: str, names: tuple[str, ...]) -> str:
    return rapidfuzz.process.extractOne(label, names, scorer=rapidfuzz.distance.Levenshtein.distance)[0]


def _as_float(value: str | None) -> float | None:
    return float(value) if value is not None else None


def _clean_value_text(text: str) -> str:
    for x in _AFFIX_REPLACEMENTS:
        text = text.replace(x, "")
    return _REPLACE_COMPARE_RE.sub("", text).strip()


def _is_known_affix_text(text: str, item_type: ItemType | None) -> bool:
    normalized_text = keep_letters_and_spaces(_REPLACE_COMPARE_RE.sub("", text).strip()).casefold()
    return normalized_text in GameCatalog().affix_lookup(item_type).labels


def _get_aspect_from_text(text: str, name: str) -> Aspect:
    result = Aspect(text=text, name=name)
    text = _clean_value_text(text)

    if match := _ASPECT_RE.search(text):
        result.min_value = float(match["minvalue"])
        result.max_value = float(match["maxvalue"])
        result.value = float(match["affixvalue"])
    return result


def _get_aspect_from_name(text: str, name: str) -> Aspect | None:
    if (aspect_name := GameCatalog().find_aspect(name)) is not None:
        return Aspect(text=text, name=aspect_name)

    LOGGER.warning(f"Could not find an aspect representing {name} in our data.")
    return None


def _get_item_rarity(data: str) -> ItemRarity:
    return _RARITIES.get(data.lower(), ItemRarity.Common)


def _has_type_name(data: str, item_type: ItemType, *, prefix: bool = False, extra: tuple[str, ...] = ()) -> bool:
    normalized = data.strip().casefold()
    names = GameCatalog().item_type_names(item_type) + extra
    return normalized.startswith(names) if prefix else normalized.endswith(names)
