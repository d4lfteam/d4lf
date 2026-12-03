from src.game_data import ItemType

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


def primary_core_stat(class_name: str) -> str | None:
    return PRIMARY_CORE_STATS.get(class_name.casefold())
