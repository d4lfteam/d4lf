from src.perception.text import clean_str, find_number


def test_text_helpers_normalize_numbers_and_punctuation() -> None:
    assert find_number("Damage +1,234", 0) == 1234
    assert clean_str("+12% Movement Speed") == "movement speed"
