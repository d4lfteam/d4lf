import pytest

from src.game_data import ItemRarity, ItemType
from src.importing.infinitybuilds.talisman import add_talisman
from src.importing.pipeline import Variant
from src.item import Affix, Item
from src.item.filter.special import check_seal_charm_filters
from src.profiles import CharmFilterModel, DynamicCharmFilterModel


def _import_charm(label: str, rarity: str, *affixes: str) -> list[CharmFilterModel]:
    variant = Variant()
    add_talisman(variant, ItemType.Charm, label, rarity, [Affix(name=name) for name in affixes], require_gas=False)
    return variant.charm_filters


def test_imported_set_charm_matches_only_that_set() -> None:
    [spec] = _import_charm("Fer of Sescheron's Fury", "normal")
    filters = {"Build": [DynamicCharmFilterModel({"Charm": spec})]}
    charm = Item(item_type=ItemType.Charm, rarity=ItemRarity.Set)

    def matches(set_name: str) -> bool:
        charm.set = set_name
        return check_seal_charm_filters(charm, filters, "Charms", "Mythic Charm").keep

    assert matches("sescherons_fury")
    assert not matches("applied_alchemy")


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Fer of the Crucible", "berserkers_crucible"),
        ("Linta of the Threefold", "tal_rashas_threefold_way"),
        ("Mlor of the Bloodletter", "bloodletters_flow"),
        ("Phoba of Arreat", "arms_of_arreat"),
        ("Phoba of Abaddon's Flesh", "flesh_of_abaddon"),
        ("Phoba of Mefis' Fulcrum", "fulcrum_of_mefis"),
    ],
)
def test_shortened_set_names_resolve_to_the_catalog_set(label: str, expected: str) -> None:
    [charm] = _import_charm(label, "normal")

    assert (charm.set, charm.rarities) == ([expected], [ItemRarity.Set])


@pytest.mark.parametrize(
    ("rarity", "affixes", "expected"),
    [("", [], None), ("normal", [], None), ("normal", ["all_stats"], []), ("rare", [], [ItemRarity.Rare])],
)
@pytest.mark.parametrize("label", ["Fer of Lethality", "Charm"])
def test_charm_without_a_known_set_needs_another_criterion(label, rarity, affixes, expected) -> None:
    charms = _import_charm(label, rarity, *affixes)

    assert [charm.rarities for charm in charms] == ([] if expected is None else [expected])
    assert not any(charm.set for charm in charms)
