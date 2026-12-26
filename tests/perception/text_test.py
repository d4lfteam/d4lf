import rapidfuzz

from src.game_data import AffixLabels
from src.perception.text import clean_str, closest_match, find_number


def test_text_helpers_normalize_numbers_and_punctuation() -> None:
    assert find_number("Damage +1,234", 0) == 1234
    assert clean_str("+12% Movement Speed") == "movement speed"


def test_exact_affix_match_preserves_first_key_without_fuzzy_search(mocker) -> None:
    labels = AffixLabels({"one": "damage", "two": "damage"})
    fuzzy = mocker.patch("src.perception.text.rapidfuzz.process.extractOne")
    assert closest_match("damage", labels) == "one"
    fuzzy.assert_not_called()


def test_approximate_and_subset_matches_use_their_own_candidates() -> None:
    labels = AffixLabels({"one": "damage", "two": "armor"})
    assert closest_match("armour", labels) == "two"
    assert closest_match("armor", {"other": "armor"}) == "other"


def test_fuzzy_cache_uses_ordered_labels_and_returns_current_catalog_key(mocker):

    fuzzy = mocker.spy(rapidfuzz.process, "extractOne")
    labels = AffixLabels({"first": "aa1", "second": "aa2"})
    assert closest_match("aa0", labels) == "first"
    assert closest_match("aa0", labels) == "first"
    assert closest_match("aa0", AffixLabels({"new": "aa1", "second": "aa2"})) == "new"
    fuzzy.assert_called_once()
    assert closest_match("aa0", AffixLabels({"second": "aa2", "first": "aa1"})) == "second"
