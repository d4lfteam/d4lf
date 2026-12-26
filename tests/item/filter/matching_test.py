import pytest

from src.item import Affix, AffixType, Item
from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.matching import match_affixes_count, missing_affix_names
from src.item.filter.rules import LoadedRules
from src.profiles import AffixFilterCountModel, AffixFilterModel

from .conftest import aspects, charms, filters, seals


@pytest.mark.parametrize(("_name", "result", "item"), aspects, ids=[name for name, _, _ in aspects])
def test_aspects(_name: str, result: list[str], item: Item) -> None:
    test_filter = FilterEvaluator(
        LoadedRules(aspect_upgrade_filters={filters.aspects_filters.name: filters.aspects_filters.aspect_upgrades})
    )
    assert sorted(match.profile for match in test_filter.should_keep(item).matched) == sorted(result)


@pytest.mark.parametrize(("_name", "result", "item"), seals, ids=[name for name, _, _ in seals])
def test_seals(_name: str, result: list[str], item: Item) -> None:
    test_filter = FilterEvaluator(LoadedRules(seal_filters={filters.seal_charm.name: filters.seal_charm.seals}))
    matches = test_filter.should_keep(item).matched
    assert sorted(match.profile for match in matches) == sorted(result)
    for match in matches:
        if match.profile.startswith("seal_charm.Seals."):
            assert match.matched_affixes


@pytest.mark.parametrize(("_name", "result", "item"), charms, ids=[name for name, _, _ in charms])
def test_charms(_name: str, result: list[str], item: Item) -> None:
    test_filter = FilterEvaluator(LoadedRules(charm_filters={filters.seal_charm.name: filters.seal_charm.charms}))
    matches = test_filter.should_keep(item).matched
    assert sorted(match.profile for match in matches) == sorted(result)
    for match in matches:
        if match.profile in {"seal_charm.Charms.basic_magic", "seal_charm.Charms.speed"}:
            assert match.matched_affixes
        if match.profile == "seal_charm.Charms.wanted_set":
            assert match.set_match
        if match.profile == "seal_charm.Charms.wanted_unique_aspect":
            assert match.aspect_match


@pytest.mark.parametrize(
    ("expected", "max_count", "item_affixes", "missing"),
    [
        (
            [AffixFilterModel(name="dexterity"), AffixFilterModel(name="armor"), AffixFilterModel(name="maximum_life")],
            3,
            [Affix(name="dexterity"), Affix(name="armor")],
            ["maximum_life"],
        ),
        (
            [AffixFilterModel(name="dexterity"), AffixFilterModel(name="armor"), AffixFilterModel(name="maximum_life")],
            2,
            [Affix(name="dexterity"), Affix(name="armor"), Affix(name="maximum_life")],
            [],
        ),
        (
            [AffixFilterModel(name="armor"), AffixFilterModel(name="armor")],
            2,
            [Affix(name="armor"), Affix(name="dexterity")],
            ["armor"],
        ),
        (
            [AffixFilterModel(name="armor", value=50)],
            1,
            [Affix(name="armor", value=40, min_value=30, max_value=60)],
            ["armor"],
        ),
        (
            [AffixFilterModel(name="armor", min_percent_of_affix=80)],
            1,
            [Affix(name="armor", value=40, min_value=30, max_value=60)],
            ["armor"],
        ),
        (
            [AffixFilterModel(name="armor", value=50)],
            1,
            [Affix(name="armor", value=55, min_value=30, max_value=60)],
            [],
        ),
    ],
    ids=[
        "absent_affix",
        "present_affix_beyond_max_count",
        "duplicate_requirement",
        "below_value_threshold",
        "below_min_percent_of_affix",
        "meets_value_threshold",
    ],
)
def test_missing_affix_names(
    expected: list[AffixFilterModel], max_count: int, item_affixes: list[Affix], missing: list[str]
) -> None:
    pool = [AffixFilterCountModel(count=expected, min_count=1, max_count=max_count)]

    assert missing_affix_names(pool, item_affixes) == missing


def test_tied_assignments_use_item_order_for_greater_affix_constraint() -> None:
    pool = [
        AffixFilterCountModel(count=[AffixFilterModel(name="armor"), AffixFilterModel(name="armor", want_greater=True)])
    ]
    normal_armor = Affix(name="armor")
    greater_armor = Affix(name="armor", type=AffixType.greater)

    matched = match_affixes_count(pool, [normal_armor, greater_armor], min_greater_affix_count=1)

    assert matched == [normal_armor, greater_armor]
    assert match_affixes_count(pool, [greater_armor, normal_armor], min_greater_affix_count=1) == []


def test_threshold_failure_leaves_affix_available_for_later_requirement() -> None:
    armor = Affix(name="armor", value=30)
    group = AffixFilterCountModel(
        count=[AffixFilterModel(name="armor", value=40), AffixFilterModel(name="armor", value=20)], min_count=1
    )
    assert match_affixes_count([group], [armor]) == [armor]
    assert missing_affix_names([group], [armor]) == ["armor"]
