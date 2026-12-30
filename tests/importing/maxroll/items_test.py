import logging
from typing import TYPE_CHECKING

import pytest

from src.game_data import ItemType
from src.importing.maxroll.items import CHARM_SLOT_AFFIX_ID, AffixResolver, find_item_type
from src.item import AffixType

if TYPE_CHECKING:
    from src.importing.maxroll.models import GameAffix, GameAttribute, GameData

SKILL_TAG = -466462940
ATTRIBUTE_NAMES = {
    20: "Dexterity",
    30: "Unknown_Attribute",
    106: "Damage_Bonus_To_Near",
    166: "Resource_Regen_Per_Second",
    828: "Set_Item_Count",
    1158: "Skill_Rank_Skill_Tag_Bonus",
    -2147483367: "Bucketed_Multiplicative_Damage_Type",
}
PYROMANCY_SKILL_RANKS: GameAffix = {
    "id": 2,
    "attributes": [{"id": 1158, "param": SKILL_TAG, "formula": "GearAffix_SkillRankBonus_1to2"}],
}


def game_data(affixes: dict[str, GameAffix]) -> GameData:
    return {
        "affixes": affixes,
        "attributes": {str(attribute_id): {"name": name} for attribute_id, name in ATTRIBUTE_NAMES.items()},
        "attributeDescriptions": {
            "dexterity": "Dexterity",
            "damage_bonus_to_near": "+[{value}*100|1%|] Damage to Close Enemies",
        },
        "classes": {
            "0": {"name": "Sorcerer", "primaryResource": {"type": 0}},
            "1": {"name": "Druid", "primaryResource": {"type": 5}},
            "2": {"name": "Barbarian", "primaryResource": {"type": 1}},
        },
        "skills": {"Barb_Bash": {"id": 77, "name": "Bash"}},
        "uiStrings": {
            "damageType": {"0": "Physical", "1": "Fire"},
            "resourceType": {"0": "Mana", "1": "Fury", "5": "Spirit"},
        },
    }


def _resolve(
    affix: GameAffix,
    *,
    key: str = "Affix",
    item_type: ItemType = ItemType.Amulet,
    class_name: str = "Barbarian",
    siblings: dict[str, GameAffix] | None = None,
) -> list[str]:
    data = game_data({key: {"id": 1, **affix}} | (siblings or {}))
    resolver = AffixResolver(data, class_name, import_greater_affixes=False)
    return [affix.name for affix in resolver.resolve([{"nid": 1}], item_type)]


@pytest.mark.parametrize(
    ("type_name", "expected"),
    [
        ("Sword2H", ItemType.Sword2H),
        ("ChestArmor", ItemType.ChestArmor),
        ("StaffSorcerer", ItemType.Staff),
        ("FocusBookOffHand", ItemType.Focus),
        ("Lorebook", None),
    ],
)
def test_find_item_type(type_name: str, expected: ItemType | None) -> None:
    assert find_item_type(type_name) == expected


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ({"id": 1, "param": 1, "formula": "GearAffix_DamageType"}, "fire_damage_multiplier"),
        ({"id": 1, "param": 1, "formula": "GearAffix_Resistance_Single"}, "fire_resistance"),
        ({"id": 166, "param": 1, "formula": "GearAffix_Resource_Per_Second"}, "fury_regeneration"),
        ({"id": 1, "param": 1, "formula": "GearAffix_Resource_On_Kill"}, "fury_on_kill"),
        ({"id": 1, "param": 77, "formula": "GearAffix_SkillRankBonus"}, "to_bash"),
        ({"id": -2147483367, "param": 0}, "physical_damage_multiplier"),
        ({"id": 166, "param": 1}, "fury_regeneration"),
        ({"id": 1158, "param": SKILL_TAG}, "to_pyromancy_skills"),
        ({"id": 1158, "param": SKILL_TAG, "formula": "AffixIgnoreModifiers1to2"}, "to_pyromancy_skills"),
        ({"id": 20}, "dexterity"),
    ],
)
def test_affixes_are_described_by_their_attribute(attribute: GameAttribute, expected: str) -> None:
    siblings = {"X2_SkillRankBonus_Sorc_Category_Pyromancy": PYROMANCY_SKILL_RANKS}

    assert _resolve({"attributes": [attribute]}, siblings=siblings, class_name="Sorcerer") == [expected]


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("X2_SkillRankBonus_Sorc_Category_Shock", ["to_shock_skills"]),
        ("X2_SkillRankBonus_AllSkills", ["to_all_skills"]),
        ("SkillRankBonus_Category_Bludgeoning", ["to_combat_skills"]),
        ("Unknown_SkillRankBonus", []),
    ],
)
def test_skill_rank_label_comes_from_the_affix_key(key: str, expected: list[str]) -> None:
    attribute: GameAttribute = {"id": 1158, "param": 5, "formula": "GearAffix_SkillRankBonus"}

    assert _resolve({"attributes": [attribute]}, key=key) == expected


def test_skill_rank_label_prefers_a_related_description() -> None:
    attribute: GameAttribute = {"id": 1158, "param": 5, "formula": "GearAffix_SkillRankBonus"}
    sibling: GameAffix = {
        "id": 2,
        "attributes": [attribute],
        "desc": "+{c_number}[Skill_Rank_Skill_Tag_Bonus(1856650534)||]{/c} {c_important}Ultimate{/c} Skills",
    }

    assert _resolve({"attributes": [attribute]}, siblings={"Sibling": sibling}) == ["to_ultimate_skills"]


@pytest.mark.parametrize(
    ("affix", "expected"),
    [
        (
            {
                "attributes": [{"id": 106, "formula": "GearAffix_DamageType"}],
                "desc": "{c_set}Way of the Blurring Blade{/c}:\r\n+{c_number}[x]{/c} to Nearby Enemies",
            },
            ["way_of_the_blurring_blade_damage_to_close_enemies"],
        ),
        ({"attributes": [{"id": 106}], "desc": "No set"}, []),
    ],
)
def test_set_seal_affixes_are_prefixed_with_their_set(affix: GameAffix, expected: list[str], caplog) -> None:
    key = "Talisman_SealAffix_Set_Rogue_02_DamageFromBehind"

    assert _resolve(affix, key=key, item_type=ItemType.HoradricSeal) == expected
    assert ("could not determine the set" in caplog.text) == (not expected)


def test_seal_damage_affix_reads_the_skill_from_its_description() -> None:
    affix: GameAffix = {
        "attributes": [{"id": 1, "param": 999, "formula": "GearAffix_DamageType"}],
        "desc": "{c_set}Wumba's Embrace{/c}:\r\n+{c_number}[x]{/c} {c_important}Gorilla{/c} Skill Damage",
    }

    assert _resolve(
        affix, key="Talisman_SealAffix_Set_Spiritborn_02_GorillaDamage", item_type=ItemType.HoradricSeal
    ) == ["wumbas_embrace_gorilla_skill_damage"]


def test_charm_slot_seal_affix_is_mapped() -> None:
    data = game_data({"Slot": {"id": CHARM_SLOT_AFFIX_ID}})
    resolver = AffixResolver(data, "Druid", import_greater_affixes=False)

    [affix] = resolver.resolve([{"nid": CHARM_SLOT_AFFIX_ID}], ItemType.HoradricSeal)

    assert affix.name == "charm_slot"


@pytest.mark.parametrize(
    ("affix", "level", "message"),
    [
        ({"attributes": [{"id": 828, "param": 2297198}]}, logging.INFO, "Set_Item_Count"),
        (
            {"attributes": [{"id": 255, "param": 1, "formula": "SancAffix_10%"}]},
            logging.INFO,
            "Skipping Transfiguration affix",
        ),
        ({"attributes": [{"id": 221, "formula": "SancAffix_10%"}]}, logging.INFO, "Skipping Transfiguration affix"),
        (
            {"attributes": [{"id": -2147483367, "param": 0, "formula": "SomeFutureFormula"}]},
            logging.WARNING,
            "unable to map an attribute",
        ),
        ({"attributes": [{"id": 30}]}, logging.WARNING, "Unable to map Unknown_Attribute"),
    ],
)
def test_unsupported_affixes_are_skipped_with_a_message(affix: GameAffix, level: int, message: str, caplog) -> None:
    caplog.set_level(logging.INFO, logger="src.importing.maxroll.items")

    assert _resolve(affix) == []
    [record] = caplog.records
    assert record.levelno == level
    assert message in record.message


@pytest.mark.parametrize("affix", [{"magicType": 2, "attributes": [{"id": 20}]}, {"attributes": []}])
def test_unique_powers_and_empty_affixes_are_skipped_silently(affix: GameAffix, caplog) -> None:
    assert _resolve(affix) == []
    assert not caplog.records


@pytest.mark.parametrize(
    ("class_name", "expected"),
    [
        ("Barbarian", ["fury_regeneration"]),
        ("Sorcerer", ["mana_regeneration"]),
        ("Druid", ["spirit_regeneration"]),
        ("", []),
        ("Unknown", []),
    ],
)
def test_multi_resource_regeneration_uses_the_class_resource(class_name: str, expected: list[str], caplog) -> None:
    affix: GameAffix = {"attributes": [{"id": 166, "param": param} for param in (5, 0, 1)]}

    assert _resolve(affix, class_name=class_name) == expected
    assert ("Unable to pick the resource" in caplog.text) == (not expected)


def test_resolver_preserves_reference_order_and_greater_affixes() -> None:
    data = game_data(
        {"dexterity": {"id": 1, "attributes": [{"id": 20}]}, "bash": {"id": 2, "attributes": [{"id": 1, "param": 77}]}}
    )
    resolver = AffixResolver(data, "Druid", import_greater_affixes=True)

    affixes = resolver.resolve([{"nid": 2, "greater": True}, {"nid": 1}, {"nid": 404}, {"nid": 2}], ItemType.Helm)

    assert [(affix.name, affix.type) for affix in affixes] == [
        ("to_bash", AffixType.greater),
        ("dexterity", AffixType.normal),
        ("to_bash", AffixType.normal),
    ]
