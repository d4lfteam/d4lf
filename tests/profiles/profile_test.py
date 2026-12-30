import pytest
from pydantic import ValidationError

from src.game_data import ItemRarity
from src.profiles import ProfileModel, TributeFilterModel

CAMEL_CASE = {
    "name": "build",
    "Affixes": [
        {
            "Ring": {
                "affixPool": [{"count": [{"name": "strength", "minPercentOfAffix": 80}], "minCount": 1, "maxCount": 4}],
                "inherentPool": [{"count": ["armor"]}],
                "itemType": ["ring"],
                "minGreaterAffixCount": 2,
                "minPower": 800,
                "rarity": ["rare"],
                "uniqueAspect": [{"name": "ancients_oath", "minPercentOfAspect": 90}],
            }
        }
    ],
    "AspectUpgrades": ["accelerating"],
    "Charms": [{"Life": {"affixPool": [{"count": ["maximum_life"]}], "rarity": ["rare"], "minGreaterAffixCount": 1}}],
    "Seals": [{"Cooldown": {"affixPool": [{"count": ["cooldown_reduction"]}], "rarity": ["legendary"]}}],
    "GlobalUniques": [{"profileAlias": "alias", "minGreaterAffixCount": 2, "minPercentOfAspect": 80, "minPower": 850}],
    "Sigils": {"blacklist": ["monster_cold_resist"], "rarity": ["rare"], "priority": "whitelist"},
    "Tributes": {"name": ["harmony"], "rarity": ["legendary"]},
}
SNAKE_CASE = {
    "name": "build",
    "affixes": [
        {
            "Ring": {
                "affix_pool": [
                    {"count": [{"name": "strength", "min_percent_of_affix": 80}], "min_count": 1, "max_count": 4}
                ],
                "inherent_pool": [{"count": ["armor"]}],
                "item_type": ["ring"],
                "min_greater_affix_count": 2,
                "min_power": 800,
                "rarities": ["rare"],
                "unique_aspect": [{"name": "ancients_oath", "min_percent_of_aspect": 90}],
            }
        }
    ],
    "aspect_upgrades": ["accelerating"],
    "charms": [
        {"Life": {"affix_pool": [{"count": ["maximum_life"]}], "rarities": ["rare"], "min_greater_affix_count": 1}}
    ],
    "seals": [{"Cooldown": {"affix_pool": [{"count": ["cooldown_reduction"]}], "rarities": ["legendary"]}}],
    "global_uniques": [
        {"profile_alias": "alias", "min_greater_affix_count": 2, "min_percent_of_aspect": 80, "min_power": 850}
    ],
    "sigils": {"blacklist": ["monster_cold_resist"], "rarities": ["rare"], "priority": "whitelist"},
    "tributes": {"name": ["harmony"], "rarities": ["legendary"]},
}


def test_camelcase_snake_case_and_mixed_keys_load_the_same_profile() -> None:
    profile = ProfileModel.model_validate(CAMEL_CASE)

    assert ProfileModel.model_validate(SNAKE_CASE) == profile
    assert ProfileModel.model_validate(CAMEL_CASE | {"Affixes": SNAKE_CASE["affixes"]}) == profile
    ring = profile.affixes[0].root["Ring"]
    assert (ring.min_power, ring.min_greater_affix_count, ring.rarities) == (800, 2, [ItemRarity.Rare])
    assert (ring.affix_pool[0].min_count, ring.affix_pool[0].max_count) == (1, 4)
    assert ring.affix_pool[0].count[0].min_percent_of_affix == 80
    assert ring.unique_aspect[0].min_percent_of_aspect == 90
    assert profile.global_uniques[0].profile_alias == "alias"
    assert profile.charms[0].root["Life"].affix_pool[0].count[0].name == "maximum_life"


@pytest.mark.parametrize(("by_alias", "expected"), [(True, CAMEL_CASE), (False, SNAKE_CASE)])
def test_export_uses_requested_naming(by_alias, expected) -> None:
    exported = ProfileModel.model_validate(CAMEL_CASE).model_dump(by_alias=by_alias, exclude_none=True)

    assert exported.keys() == expected.keys()
    for section in ("Affixes", "Charms", "Seals"):
        key = section if by_alias else section.lower()
        ((name, config),) = expected[key][0].items()
        assert config.keys() <= exported[key][0][name].keys()
    uniques = "GlobalUniques" if by_alias else "global_uniques"
    assert exported[uniques] == expected[uniques]
    assert ProfileModel.model_validate(exported) == ProfileModel.model_validate(CAMEL_CASE)


@pytest.mark.parametrize("section", ["Tributes", "Paragon"])
def test_sections_require_mappings(section: str) -> None:
    with pytest.raises(ValidationError, match=section):
        ProfileModel.model_validate({"name": "test", section: []})


def test_missing_and_empty_tributes_are_distinct() -> None:
    assert ProfileModel(name="test").tributes is None
    assert ProfileModel.model_validate({"name": "test", "Tributes": {}}).tributes == TributeFilterModel()


def test_invalid_aspect_upgrades_fail() -> None:
    message = "The following aspects in AspectUpgrades do not exist in our data: invalid_aspect_123"
    with pytest.raises(ValidationError, match=message):
        ProfileModel(name="test", AspectUpgrades=["accelerating", "invalid_aspect_123"])
