from src.game_data import ItemRarity
from src.perception.parser.details import _get_item_rarity


def test_parser_details_maps_rarity_labels() -> None:
    assert _get_item_rarity("legendary") is ItemRarity.Legendary
