import pytest

from src.importing.d4guides.stats import primary_core_stat


@pytest.mark.parametrize(
    ("class_name", "expected"),
    [
        ("Barbarian", "strength"),
        ("Druid", "willpower"),
        ("Necromancer", "intelligence"),
        ("Paladin", "strength"),
        ("Rogue", "dexterity"),
        ("Sorcerer", "intelligence"),
        ("Spiritborn", "dexterity"),
        ("Warlock", "willpower"),
    ],
)
def test_primary_core_stat_uses_build_class(class_name: str, expected: str) -> None:
    assert primary_core_stat(class_name) == expected
