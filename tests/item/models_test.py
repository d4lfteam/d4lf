import pytest

from src.game_data import ItemType
from src.item import Affix, AffixType, Aspect, Item


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (Affix(name="armor", value=10), Affix(name="armor", value=10, text="10 Armor")),
        (
            Aspect(name="accelerating", value=20),
            Aspect(name="accelerating", value=20, text="roll", min_value=10, max_value=30),
        ),
        (Item(name="helm", affixes=[Affix(name="armor")]), Item(name="helm", affixes=[Affix(name="armor")])),
        (Item(name="helm", original_name="a"), Item(name="helm", original_name="b")),
    ],
)
def test_equality_ignores_display_only_fields(first, second) -> None:
    assert first == second


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (Affix(name="armor", value=10), Affix(name="armor", value=11)),
        (Affix(name="armor", type=AffixType.greater), Affix(name="armor")),
        (Aspect(name="accelerating", value=20), Aspect(name="accelerating", value=21)),
        (Item(name="helm", item_type=ItemType.Helm), Item(name="helm", item_type=ItemType.Boots)),
        (Item(name="helm", power=800), Item(name="helm", power=750)),
    ],
)
def test_equality_compares_matching_fields(first, second) -> None:
    assert first != second
