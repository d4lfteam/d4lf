from src.game_data import ItemRarity
from src.perception.parser.details import _get_item_rarity, _match_affix_name


def test_parser_details_maps_rarity_labels() -> None:
    assert _get_item_rarity("legendary") is ItemRarity.Legendary


def test_fuzzy_affix_matches_use_catalog_order_for_ties() -> None:
    assert _match_affix_name("ab", ("ac", "ad")) == "ac"
    assert _match_affix_name("ab", ("ad", "ac")) == "ad"
