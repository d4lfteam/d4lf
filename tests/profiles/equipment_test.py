import pytest
from pydantic import ValidationError

from src.game_data import ItemType
from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel

CHARM_AFFIX = "bonus_kill_experience"
SEAL_AFFIX = "adept_action_damage_reduction_while_moving"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chest armor", [ItemType.ChestArmor]),
        ("custom type incense", [ItemType.Incense]),
        ("Helm", [ItemType.Helm]),
        (ItemType.Ring, [ItemType.Ring]),
        (["chest armor", "helm"], [ItemType.ChestArmor, ItemType.Helm]),
    ],
)
def test_item_type_accepts_labels_and_names(text, expected) -> None:
    assert ItemFilterModel(item_type=text).item_type == expected


@pytest.mark.parametrize(
    ("model", "data", "message"),
    [
        (ItemFilterModel, {"uniqueAspect": ["ancients_oath", "Ancients Oath"]}, "uniqueAspect names must be unique"),
        (CharmFilterModel, {"uniqueAspect": ["ancients_oath", "Ancients Oath"]}, "uniqueAspect names must be unique"),
        (ItemFilterModel, {"affixPool": [{"count": [CHARM_AFFIX]}]}, f"affixPool affix {CHARM_AFFIX} does not exist"),
        (
            ItemFilterModel,
            {"inherentPool": [{"count": [SEAL_AFFIX]}]},
            f"inherentPool affix {SEAL_AFFIX} does not exist",
        ),
        (CharmFilterModel, {"affixPool": [{"count": [SEAL_AFFIX]}]}, f"affixPool affix {SEAL_AFFIX} does not exist"),
        (SealFilterModel, {"affixPool": [{"count": [CHARM_AFFIX]}]}, f"affixPool affix {CHARM_AFFIX} does not exist"),
        (CharmFilterModel, {"unexpected": True}, "Extra inputs are not permitted"),
        (CharmFilterModel, {"set": ["invalid set"]}, "set invalid_set does not exist"),
        (CharmFilterModel, {"set": ["Sescherons Fury", "sescherons_fury"]}, "set names must be unique"),
        (
            CharmFilterModel,
            {"set": ["Sescherons Fury"], "uniqueAspect": ["tuskhelm_of_joritz_the_mighty"]},
            "can't define both set and unique aspect",
        ),
    ],
)
def test_invalid_filters_fail(model, data, message) -> None:
    with pytest.raises(ValidationError, match=message):
        model.model_validate(data)


def test_charm_and_seal_accept_their_own_affixes() -> None:
    charm = CharmFilterModel(affix_pool=[{"count": [CHARM_AFFIX]}])
    seal = SealFilterModel(affix_pool=[{"count": [SEAL_AFFIX]}])
    assert charm.affix_pool[0].count[0].name == CHARM_AFFIX
    assert seal.affix_pool[0].count[0].name == SEAL_AFFIX


def test_set_and_aspect_names_are_normalized() -> None:
    assert CharmFilterModel(set=["Breath of the Frozen Sea"]).set == ["breath_of_the_frozen_sea"]
    assert (
        CharmFilterModel.model_validate({"uniqueAspect": ["Fractured Winterglass"]}).unique_aspect[0].name
        == "fractured_winterglass"
    )
