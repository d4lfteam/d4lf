import pytest

from src.game_data import ItemRarity, ItemType
from src.item import Affix, Item
from src.item.filter import FilterEvaluator
from src.item.filter.rules import LoadedRules
from src.profiles import TributeFilterModel
from src.settings import GeneralModel

from .conftest import filters, fixtures

SIGILS = fixtures.sigils

CATEGORIES = {
    "filter_equipment": (
        LoadedRules(affix_filters={"profile": filters.affix.affixes}),
        Item(
            item_type=ItemType.Helm,
            power=725,
            rarity=ItemRarity.Rare,
            affixes=[
                Affix(name="intelligence", value=10),
                Affix(name="cooldown_reduction", value=10),
                Affix(name="maximum_life", value=700),
                Affix(name="total_armor", value=10),
            ],
        ),
        Item(item_type=ItemType.Helm, power=725, rarity=ItemRarity.Rare),
        Item(item_type=ItemType.Helm, power=900, rarity=ItemRarity.Mythic),
    ),
    "filter_sigils": (
        LoadedRules(sigil_filters={"profile": filters.sigil.sigils}),
        SIGILS.sigil_jalal,
        SIGILS.sigil_rare_blacklisted,
        SIGILS.sigil_mythic_fallback,
    ),
    "filter_tributes": (
        LoadedRules(tribute_filters={"profile": TributeFilterModel(name=["tribute_of_harmony"])}),
        Item(name="tribute_of_harmony", item_type=ItemType.Tribute, rarity=ItemRarity.Magic),
        Item(name="tribute_of_fake", item_type=ItemType.Tribute, rarity=ItemRarity.Magic),
        Item(name="tribute_of_fake", item_type=ItemType.Tribute, rarity=ItemRarity.Mythic),
    ),
    "filter_seals": (
        LoadedRules(seal_filters={"profile": filters.seal_charm.seals}),
        fixtures.seals.seals[0][2],
        Item(item_type=ItemType.HoradricSeal, rarity=ItemRarity.Rare),
        Item(item_type=ItemType.HoradricSeal, rarity=ItemRarity.Mythic),
    ),
    "filter_charms": (
        LoadedRules(charm_filters={"profile": filters.seal_charm.charms}),
        fixtures.charms.charms[0][2],
        Item(item_type=ItemType.Charm, rarity=ItemRarity.Rare),
        Item(item_type=ItemType.Charm, rarity=ItemRarity.Mythic),
    ),
}


@pytest.mark.parametrize("setting", CATEGORIES)
def test_category_keeps_matches_and_mythics_only_while_enabled(setting: str) -> None:
    rules, matching, non_matching, mythic = CATEGORIES[setting]

    enabled = [FilterEvaluator(rules).should_keep(item) for item in (matching, non_matching, mythic)]
    assert [(result.keep, result.skipped) for result in enabled] == [(True, False), (False, False), (True, False)]

    disabled_filter = FilterEvaluator(rules, GeneralModel.model_validate({setting: False}))
    for item in (matching, non_matching, mythic):
        result = disabled_filter.should_keep(item)
        assert (result.keep, result.skipped, result.matched) == (False, True, [])


@pytest.mark.parametrize(
    ("item", "keep"),
    [
        (SIGILS.sigil_jalal, True),
        (Item(name="tribute_of_harmony", rarity=ItemRarity.Magic, item_type=ItemType.Tribute), True),
        (Item(item_type=ItemType.HoradricSeal, rarity=ItemRarity.Rare), False),
        (Item(item_type=ItemType.Charm, rarity=ItemRarity.Rare), False),
        (Item(item_type=ItemType.Helm), False),
    ],
    ids=["sigil", "tribute", "seal", "charm", "helm_without_power"],
)
def test_without_rules_only_unfiltered_categories_are_kept(item: Item, keep: bool) -> None:
    result = FilterEvaluator(LoadedRules()).should_keep(item)
    assert (result.keep, result.skipped) == (keep, False)


def test_disabled_sigils_skip_escalation_before_sigil_behavior() -> None:
    result = FilterEvaluator(LoadedRules(), GeneralModel(filter_sigils=False)).should_keep(
        Item(item_type=ItemType.EscalationSigil, name="escalation")
    )
    assert result.skipped
    assert result.matched == []
