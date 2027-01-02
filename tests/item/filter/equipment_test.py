import pytest

from src.game_data import ItemRarity, ItemType
from src.item import Affix, AffixType, Item
from src.profiles import AffixFilterCountModel, AffixFilterModel, ItemFilterModel, ProfileModel

from .conftest import evaluator, filters, fixtures

TABLES = (
    (filters.affix, fixtures.affixes.affixes),
    (filters.global_unique, fixtures.uniques.global_uniques),
    (filters.unique_affixes, fixtures.uniques.uniques_with_affixes),
    (filters.aspects_filters, fixtures.aspects.aspects),
)
CASES = [
    pytest.param(profile, expected, item, id=f"{profile.name}-{name}")
    for profile, cases in TABLES
    for name, expected, item in cases
]


@pytest.mark.parametrize(("profile", "expected", "item"), CASES)
def test_equipment_matches(profile: ProfileModel, expected: list[str], item: Item) -> None:
    assert sorted(match.profile for match in evaluator(profile).should_keep(item).matched) == sorted(expected)


@pytest.mark.parametrize(("_name", "keep", "item"), fixtures.uniques.simple_mythics)
def test_mythic_always_kept(_name: str, keep: bool, item: Item) -> None:
    assert evaluator(filters.always_keep_mythics).should_keep(item).keep == keep


@pytest.mark.parametrize(
    ("rarity", "expected"),
    [
        (ItemRarity.Rare, {"rarity_test.RareOnly", "rarity_test.AnyRarity"}),
        (ItemRarity.Legendary, {"rarity_test.AnyRarity"}),
    ],
)
def test_affix_rarity_gate(rarity: ItemRarity, expected: set[str]) -> None:
    boots = Item(item_type=ItemType.Boots, power=900, rarity=rarity, affixes=[Affix(name="movement_speed", value=10)])
    assert {match.profile for match in evaluator(filters.affix_rarity).should_keep(boots).matched} == expected


def _helm_profile(**config) -> ProfileModel:
    return ProfileModel(name="build", affixes=[{"Helm": ItemFilterModel(item_type=[ItemType.Helm], **config)}])


def _pool(*affixes: AffixFilterModel | str, **bounds: int) -> list[AffixFilterCountModel]:
    count = [AffixFilterModel(name=affix) if isinstance(affix, str) else affix for affix in affixes]
    return [AffixFilterCountModel(count=count, **bounds)]


def _helm(*affixes: Affix, inherent: tuple[Affix, ...] = ()) -> Item:
    return Item(
        item_type=ItemType.Helm, power=900, rarity=ItemRarity.Rare, affixes=list(affixes), inherent=list(inherent)
    )


def test_duplicate_affix_requirements_match_distinct_item_rows() -> None:
    test_filter = evaluator(_helm_profile(affix_pool=_pool("armor", "armor")))
    first_armor, second_armor = Affix(name="armor", value=100), Affix(name="armor", value=200)

    assert not test_filter.should_keep(_helm(first_armor)).keep
    result = test_filter.should_keep(_helm(first_armor, second_armor))

    assert result.keep
    assert result.matched[0].matched_affixes[0] is first_armor
    assert result.matched[0].matched_affixes[1] is second_armor


@pytest.mark.parametrize("greater_first", [False, True], ids=["direct_match", "requires_backtracking"])
def test_duplicate_affix_requirements_assign_value_and_greater_constraints(greater_first: bool) -> None:
    pool = _pool("armor", AffixFilterModel(name="armor", value=200, want_greater=True))
    normal_armor = Affix(name="armor", value=100)
    greater_armor = Affix(name="armor", value=200, type=AffixType.greater)
    affixes = [greater_armor, normal_armor] if greater_first else [normal_armor, greater_armor]

    result = evaluator(_helm_profile(min_greater_affix_count=1, affix_pool=pool)).should_keep(_helm(*affixes))

    assert result.keep
    assert result.matched[0].matched_affixes[0] is normal_armor
    assert result.matched[0].matched_affixes[1] is greater_armor


def test_match_reports_filter_affixes_and_inherents_missing_from_item() -> None:
    profile = _helm_profile(
        affix_pool=_pool("dexterity", "maximum_resource", "shadow_resistance", min_count=2),
        inherent_pool=_pool("maximum_life", "armor", min_count=1),
    )
    helm = _helm(
        Affix(name="dexterity"), Affix(name="maximum_resource"), Affix(name="lucky"), inherent=(Affix(name="armor"),)
    )

    (match,) = evaluator(profile).should_keep(helm).matched

    assert [affix.name for affix in match.matched_affixes] == ["dexterity", "maximum_resource", "armor"]
    assert match.missing_affixes == ["shadow_resistance", "maximum_life"]


def test_highlight_limit_keeps_first_match_but_reports_only_truly_missing_affixes() -> None:
    pool = _pool("armor", AffixFilterModel(name="armor", value=200), "dexterity", min_count=1, max_count=1)
    high, low = Affix(name="armor", value=200), Affix(name="armor", value=100)

    (match,) = evaluator(_helm_profile(affix_pool=pool)).should_keep(_helm(high, low)).matched

    assert match.matched_affixes == [high]
    assert match.missing_affixes == ["dexterity"]
