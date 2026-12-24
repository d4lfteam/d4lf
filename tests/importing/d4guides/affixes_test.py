import pytest

from src.game_data import GameCatalog
from src.importing.d4guides.affixes import to_affix
from src.item import AffixType


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Maximum Life", "maximum_life"),
        ("x% Critical Strike Damage Multiplier", "critical_strike_damage_multiplier"),
        ("Skill Ranks to Minion Skills", "to_minion_skills"),
        ("[150 - 180] All Stats", "all_stats"),
    ],
)
def test_to_affix_matches_normalized_names(mock_ini_loader, text: str, expected: str) -> None:
    affix = to_affix(text, GameCatalog().affix_dict)

    assert affix is not None
    assert affix.name == expected
    assert affix.type == AffixType.normal


def test_to_affix_marks_greater(mock_ini_loader) -> None:
    affix = to_affix("Maximum Life", GameCatalog().affix_dict, greater=True)

    assert affix is not None
    assert affix.type == AffixType.greater


def test_to_affix_skips_unknown_text(mock_ini_loader, caplog) -> None:
    with caplog.at_level("INFO", logger="src.importing.d4guides.affixes"):
        assert to_affix("Unsupported Seasonal Power", GameCatalog().affix_dict) is None

    assert "Unsupported Seasonal Power" in caplog.text


def test_normalized_duplicates_respect_current_catalog_order() -> None:
    names = {"first": "Dexterity", "dexterity": "Dexterity"}
    match = to_affix("Dexterity", names)
    assert match is not None
    assert match.name == "first"
    del names["first"]
    match = to_affix("Dexterity", names)
    assert match is not None
    assert match.name == "dexterity"
