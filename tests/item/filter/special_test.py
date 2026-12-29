import logging

import pytest

from src.game_data import ItemRarity, ItemType
from src.item import Affix, Item
from src.profiles import ProfileModel, SigilPriority, TributeFilterModel

from .conftest import evaluator, filters, fixtures

SIGILS = fixtures.sigils
TABLES = (
    (filters.seal_charm, fixtures.seals.seals),
    (filters.seal_charm, fixtures.charms.charms),
    (filters.sigil, SIGILS.sigils),
    (filters.tributes, fixtures.tributes.tributes),
)
CASES = [
    pytest.param(profile, expected, item, id=f"{profile.name}-{name}")
    for profile, cases in TABLES
    for name, expected, item in cases
]


@pytest.mark.parametrize(("profile", "expected", "item"), CASES)
def test_special_items_match(profile: ProfileModel, expected: list[str], item: Item) -> None:
    matches = evaluator(profile).should_keep(item).matched
    assert sorted(match.profile for match in matches) == sorted(expected)
    for match in matches:
        if match.profile.startswith("seal_charm."):
            is_set = match.profile == "seal_charm.Charms.wanted_set"
            is_aspect = match.profile == "seal_charm.Charms.wanted_unique_aspect"
            assert (match.set_match, match.aspect_match) == (is_set, is_aspect)
            assert bool(match.matched_affixes) is not (is_set or is_aspect)


@pytest.mark.parametrize(
    ("profile", "item", "kept"),
    [
        (filters.sigil_whitelist_only, SIGILS.sigil_jalal, False),
        (filters.sigil_whitelist_only, SIGILS.sigil_priority, True),
        (filters.sigil_blacklist_only, SIGILS.sigil_jalal, True),
        (filters.sigil_blacklist_only, SIGILS.sigil_priority, False),
        (filters.sigil_blacklist_only, SIGILS.sigil_derived_rare, True),
        (filters.sigil_rarity_rare_only, SIGILS.sigil_derived_rare, True),
        (filters.sigil_rarity_rare_only, SIGILS.sigil_derived_legendary, False),
        (filters.sigil_rarity_rare_with_blacklist, SIGILS.sigil_rare_blacklisted, False),
        (filters.sigil_rarity_rare_with_blacklist, SIGILS.sigil_derived_rare, True),
        (filters.sigil_rarity_rare_with_blacklist, SIGILS.sigil_derived_legendary, False),
        (filters.sigil_rarity_rare_with_whitelist, SIGILS.sigil_derived_legendary, True),
        (filters.sigil_rarity_rare_with_whitelist, SIGILS.sigil_derived_rare, True),
        (filters.sigil_rarity_rare_with_whitelist, SIGILS.sigil_unknown_rarity, True),
    ],
)
def test_sigil_lists_and_rarities(profile: ProfileModel, item: Item, kept: bool) -> None:
    matched = [match.profile for match in evaluator(profile).should_keep(item).matched]
    assert matched == ([profile.name] if kept else [])


def test_sigil_priority_decides_between_whitelist_and_blacklist() -> None:
    rare_whitelist = filters.sigil_rarity_rare_with_whitelist.model_copy(deep=True)
    rare_whitelist.sigils.blacklist = filters.sigil_rarity_rare_with_blacklist.sigils.blacklist
    for profile, item in (
        (filters.sigil_priority.model_copy(deep=True), SIGILS.sigil_priority),
        (rare_whitelist, SIGILS.sigil_rare_blacklisted),
    ):
        assert evaluator(profile).should_keep(item).matched == []
        profile.sigils.priority = SigilPriority.whitelist
        assert evaluator(profile).should_keep(item).matched[0].profile == profile.name


def test_mythic_sigil_always_kept() -> None:
    result = evaluator(filters.sigil).should_keep(SIGILS.sigil_mythic_fallback)
    assert result.matched[0].profile == "Mythic Sigil"


def test_sigil_rarity_gate_drops_unknown_rarity(caplog) -> None:
    with caplog.at_level(logging.DEBUG, logger="src.game_data.sigil_rules"):
        result = evaluator(filters.sigil_rarity_rare_only).should_keep(SIGILS.sigil_unknown_rarity)
    assert result.matched == []
    assert any("Could not resolve sigil rarity" in record.message for record in caplog.records)


@pytest.mark.parametrize(
    ("tributes", "name", "rarity", "kept"),
    [
        (TributeFilterModel(name=["tribute_of_harmony"]), "tribute_of_harmony", ItemRarity.Magic, True),
        (TributeFilterModel(name=["tribute_of_harmony"]), "tribute_of_harmony", ItemRarity.Legendary, True),
        (TributeFilterModel(name=["tribute_of_harmony"]), "tribute_of_fake", ItemRarity.Legendary, False),
        (TributeFilterModel(rarities=[ItemRarity.Legendary]), "tribute_of_harmony", ItemRarity.Legendary, True),
        (TributeFilterModel(rarities=[ItemRarity.Legendary]), "tribute_of_fake", ItemRarity.Legendary, True),
        (TributeFilterModel(rarities=[ItemRarity.Legendary]), "tribute_of_harmony", ItemRarity.Magic, False),
        (TributeFilterModel(), "tribute_of_harmony", ItemRarity.Magic, False),
        (TributeFilterModel(), "tribute_of_harmony", ItemRarity.Legendary, False),
        (TributeFilterModel(), "tribute_of_harmony", ItemRarity.Mythic, True),
    ],
)
def test_tribute_name_and_rarity_filters(
    tributes: TributeFilterModel, name: str, rarity: ItemRarity, kept: bool
) -> None:
    item = Item(name=name, rarity=rarity, item_type=ItemType.Tribute)
    assert evaluator(ProfileModel(name="p", tributes=tributes)).should_keep(item).keep is kept


@pytest.mark.parametrize(
    ("section", "item_type", "present", "absent"),
    [
        ("seals", ItemType.HoradricSeal, "damage", "strength"),
        ("charms", ItemType.Charm, "movement_speed", "to_basic_skills"),
    ],
)
def test_seal_and_charm_match_reports_absent_affix_as_missing(section, item_type, present, absent) -> None:
    wanted = {"wanted": {"affixPool": [{"count": [present, absent], "min_count": 1}]}}
    profile = ProfileModel.model_validate({"name": "profile", section: [wanted]})
    item = Item(item_type=item_type, rarity=ItemRarity.Rare, affixes=[Affix(name=present)])
    (matched,) = evaluator(profile).should_keep(item).matched
    assert [affix.name for affix in matched.matched_affixes] == [present]
    assert matched.missing_affixes == [absent]
