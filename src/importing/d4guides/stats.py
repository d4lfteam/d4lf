import re
from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemRarity, ItemType
from src.importing.filters import match_to_enum

if TYPE_CHECKING:
    from collections.abc import Mapping

GEAR_SLOT_TYPES = {
    "1": ItemType.Helm,
    "2": ItemType.ChestArmor,
    "3": ItemType.Gloves,
    "4": ItemType.Legs,
    "5": ItemType.Boots,
    "6": ItemType.Amulet,
    "7": ItemType.Ring,
    "8": ItemType.Ring,
    "13": ItemType.Shield,
}
PRIMARY_CORE_STATS = {
    "barbarian": "strength",
    "druid": "willpower",
    "necromancer": "intelligence",
    "paladin": "strength",
    "rogue": "dexterity",
    "sorcerer": "intelligence",
    "spiritborn": "dexterity",
    "warlock": "willpower",
}


def normalized(value: str) -> str:
    value = value.casefold().replace("\u2019", "").replace("'", "")
    value = re.sub(r"^[+\-\d.,\[\]\s%x\u00d7]+", "", value)
    value = re.sub(r"^(?:skill\s+)?ranks?\s+to\s+", "to ", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def known_name(value: str, names: Mapping[str, str]) -> str | None:
    target = normalized(value)
    return next((key for key, label in names.items() if target in {normalized(key), normalized(label)}), None)


def known_aspect(value: str) -> str | None:
    key = value.casefold().replace("'", "").replace(",", "").replace(" ", "_")
    catalog = GameCatalog()
    if key in catalog.aspect_unique_dict:
        return key
    return next((name for name in catalog.aspect_list if normalized(name) == normalized(value)), None)


def known_unique(value: str) -> str | None:
    key = value.casefold().replace("'", "").replace(",", "").replace(" ", "_")
    return key if key in GameCatalog().aspect_unique_dict else None


def rarity(value: str) -> ItemRarity | None:
    return match_to_enum(ItemRarity, value.replace("_unique", ""), check_keys=True)


def primary_core_stat(class_name: str) -> str | None:
    return PRIMARY_CORE_STATS.get(class_name.casefold())
