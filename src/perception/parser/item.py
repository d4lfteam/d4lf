from typing import TYPE_CHECKING

from src.game_data import (
    GameCatalog,
    ItemRarity,
    ItemType,
    is_armor,
    is_consumable,
    is_jewelry,
    is_non_sigil_mapping,
    is_seal_or_charm,
    is_sigil,
    is_socketable,
    is_weapon,
)
from src.item import SeasonalAttribute
from src.perception.parser.base import _add_affixes_from_tts, _add_sigil_affixes_from_tts, _create_base_item_from_tts
from src.perception.parser.details import _is_codex_upgrade, _is_cosmetic_upgrade

if TYPE_CHECKING:
    from src.item import Item

_TERMINAL_ITEM_TYPES = (ItemType.Material, ItemType.Tribute, ItemType.Cache, ItemType.LairBossKey)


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
    tts_section = list(lines)
    if not tts_section or (item := _create_base_item_from_tts(tts_section)) is None:
        return None
    if is_sigil(item.item_type):
        return _add_sigil_affixes_from_tts(tts_section, item)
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
            f"from Diablo 4 is wrong. Please report a bug with this message. TTS: {tts_section}"
        )
        raise IndexError(msg)
    item.codex_upgrade = _is_codex_upgrade(tts_section)
    item.cosmetic_upgrade = _is_cosmetic_upgrade(tts_section)
    return _add_affixes_from_tts(tts_section, item)
