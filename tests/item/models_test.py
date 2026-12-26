from src.game_data import ItemType
from src.item.data.affix import Affix
from src.item.models import Item


def test_item_equality_includes_item_fields() -> None:
    item = Item(name="helm", item_type=ItemType.Helm, affixes=[Affix(name="armor")])
    assert item == Item(name="helm", item_type=ItemType.Helm, affixes=[Affix(name="armor")])
    assert item != Item(name="helm", item_type=ItemType.Boots, affixes=[Affix(name="armor")])


def test_item_equality_ignores_original_name_but_not_other_fields() -> None:
    assert Item(name="helm", original_name="a") == Item(name="helm", original_name="b")
    assert Item(name="helm", power=800) != Item(name="helm", power=750)
    assert Item(name="helm") != "helm"
