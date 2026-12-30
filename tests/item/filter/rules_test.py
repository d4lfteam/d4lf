from src.game_data import ItemType
from src.item import Item
from src.item.filter.rules import LoadedRules
from src.profiles import ProfileModel, TributeFilterModel

from .conftest import evaluator


def test_rules_report_any_nonempty_profile_section() -> None:
    rules = LoadedRules()
    assert not rules.has_profile_rules
    assert rules.add_profile(ProfileModel(name="empty"), paragon_name="empty") == []
    assert not rules.has_profile_rules
    # An explicit empty Tributes section keeps no tributes, so it counts as a rule.
    assert rules.add_profile(ProfileModel(name="b", tributes=TributeFilterModel()), paragon_name="b") == ["Tributes"]
    assert rules.has_profile_rules


def test_equipment_index_preserves_wildcard_order_and_deduplicates_types() -> None:
    profile = ProfileModel.model_validate(
        {"name": "mixed", "affixes": [{"first": {}}, {"ring": {"item_type": ["ring", "ring"]}}, {"last": {}}]}
    )
    ring = evaluator(profile).should_keep(Item(item_type=ItemType.Ring, power=800))
    helm = evaluator(profile).should_keep(Item(item_type=ItemType.Helm, power=800))
    assert [match.profile for match in ring.matched] == ["mixed.first", "mixed.ring", "mixed.last"]
    assert [match.profile for match in helm.matched] == ["mixed.first", "mixed.last"]
