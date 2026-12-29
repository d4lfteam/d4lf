import pytest
from pydantic import ValidationError

from src.game_data import ItemRarity
from src.profiles import SigilConditionModel, SigilFilterModel, TributeFilterModel


@pytest.mark.parametrize(
    ("data", "condition"),
    [
        ("monster_cold_resist", []),
        ({"name": "monster_cold_resist", "condition": []}, []),
        (["monster_cold_resist"], []),
        (["monster_cold_resist", "monster_fire_resist"], ["monster_fire_resist"]),
    ],
)
def test_sigil_condition_accepts_text_list_and_mapping(data, condition) -> None:
    model = SigilConditionModel.model_validate(data)
    assert (model.name, model.condition) == ("monster_cold_resist", condition)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "list cannot be empty"),
        (123, "must be str or list"),
        ("unknown_dungeon", r"affixes/dungeons do not exist: \['unknown_dungeon'\]"),
        (["monster_cold_resist", "unknown_affix"], r"affixes/dungeons do not exist: \['unknown_affix'\]"),
    ],
)
def test_invalid_sigil_condition_fails(data, message) -> None:
    with pytest.raises(ValidationError, match=message):
        SigilConditionModel.model_validate(data)


def test_blacklist_and_whitelist_must_not_overlap() -> None:
    with pytest.raises(ValidationError, match="blacklist and whitelist must not overlap"):
        SigilFilterModel.model_validate({"blacklist": ["monster_cold_resist"], "whitelist": ["monster_cold_resist"]})


@pytest.mark.parametrize(
    ("data", "names"),
    [
        ("harmony", ["tribute_of_harmony"]),
        (["harmony", "", "tribute_of_andariel"], ["tribute_of_harmony", "tribute_of_andariel"]),
        (None, []),
    ],
)
def test_tribute_names_are_normalized(data, names) -> None:
    assert TributeFilterModel(name=data).name == names


def test_invalid_tribute_name_fails() -> None:
    with pytest.raises(ValidationError, match="No tribute named invalid_123 or tribute_of_invalid_123 exists"):
        TributeFilterModel(name=["invalid_123"])


@pytest.mark.parametrize("key", ["rarity", "rarities"])
def test_tribute_rarity_loads_both_keys_and_exports_rarity(key) -> None:
    model = TributeFilterModel.model_validate({key: ["legendary"]})
    assert model.rarities == [ItemRarity.Legendary]
    assert model.model_dump(by_alias=True) == {"name": [], "rarity": [ItemRarity.Legendary]}
