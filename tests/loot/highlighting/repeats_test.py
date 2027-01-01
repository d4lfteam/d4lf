import pytest

from src.game_data import GameCatalog
from src.item import Item
from src.loot.highlighting import repeats
from src.loot.highlighting.repeats import LastParse


def test_repeats_reuse_only_identical_text_with_the_same_catalog(mocker):
    cache = LastParse()
    first, changed, reloaded = Item(), Item(), Item()
    parse = mocker.patch.object(repeats, "parse_item_text", side_effect=[first, changed, reloaded])
    lines = ["A", "100"]
    assert cache.parse(lines) is first
    assert cache.parse(lines.copy()) is first
    lines[1] = "101"
    assert cache.parse(lines) is changed
    mocker.patch.object(GameCatalog(), "affix_dict", GameCatalog().affix_dict.copy())
    assert cache.parse(lines) is reloaded
    assert parse.call_count == 3


def test_failed_parse_does_not_replace_the_last_item(mocker):
    cache = LastParse()
    first = Item()
    mocker.patch.object(repeats, "parse_item_text", side_effect=[first, ValueError("invalid item"), None])
    assert cache.parse(["A"]) is first
    with pytest.raises(ValueError, match="invalid item"):
        cache.parse(["B"])
    assert cache.parse(["B"]) is None
