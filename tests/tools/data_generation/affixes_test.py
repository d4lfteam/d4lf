import pytest

from src.tools.data_generation.affixes import (
    generate_affixes,
    is_excluded_seal_affix,
    normalise_affix_description,
    replace_numeric_value_placeholders,
)


@pytest.fixture
def affix_data(d4data):
    d4data.write("base/CoreTOC.dat.json", {"29": {"42": "Example"}, "116": {"7": "Sword"}})
    d4data.write("GBID.json", {"56": {"9": ["Basic"]}})
    d4data.strings("ItemRequirements", Sword="Swords")
    d4data.strings("NecromancerArmy", UnitType_Mage="Skeletal Mages")
    d4data.strings("SkillTags", Basic_TagName="Basic", Search_ResourceMana_TagName="Mana")
    d4data.strings("UIToolTips", Damage_Fire="Fire")
    d4data.strings("Power_Example", name="Example Skill")
    return d4data


def write_affix(d4data, name: str, *attributes: tuple[str | None, int], magic_type: int = 0) -> None:
    entries = [
        {"tAttribute": {"__eAttribute_name__": attribute, "nParam": parameter, "szAttributeFormula": {"value": "5"}}}
        for attribute, parameter in attributes
    ]
    d4data.write(f"base/meta/Affix/{name}.aff.json", {"eMagicType": magic_type, "ptItemAffixAttributes": entries})


@pytest.mark.parametrize(
    ("attribute", "parameter", "text", "expected"),
    [
        ("Skill_Rank_Bonus", 42, "+[{VALUE}] to {VALUE1}", "to example skill"),
        ("Crit_Percent_Bonus_Per_Skill_Tag", 9, "[x]% {VALUE1} Critical Chance", "basic critical chance"),
        ("Resource_Max_Bonus", 0, "+{VALUE2} Maximum {VALUE1}", "maximum mana"),
        ("Damage_Type_Percent_Bonus", 1, "[{VALUE}*100|1%|] {VALUE1} Damage", "fire damage"),
        ("Damage_Percent_Bonus_Per_Weapon_Requirement", 7, "[x] Damage with {VALUE1}", "damage with swords"),
        ("NecroArmy_Pet_Type_Damage_Bonus_Pct", 1, "[x] {VALUE1} Damage", "skeletal mages damage"),
        ("Damage_Type_Percent_Bonus", 99, "[x] {VALUE1} Damage", "damage"),
        ("Resistance#Fire_Gem", 0, "[x] to Element", "to element"),
        ("Item_Find", 0, "", None),
        (None, 0, "", None),
    ],
)
def test_generated_affix_resolves_parameter_labels(affix_data, attribute, parameter, text, expected) -> None:
    affix_data.strings("AttributeDescriptions", **({attribute: text} if text else {}))
    write_affix(affix_data, "Example", (attribute, parameter))

    assert generate_affixes(affix_data.root) == 1
    assert affix_data.generated("affixes") == ({expected.replace(" ", "_"): expected} if expected else {})


@pytest.mark.parametrize(
    ("attribute", "parameter", "label"),
    [
        ("Skill_Rank_Cap", 42, None),
        ("MaxStacks", 42, "Example"),
        ("Damage_Percent_Bonus_Per_Skill_Tag", 9, "Basic"),
        ("Primary_Resource_Gain_Bonus_Percent_Per_Weapon_Requirement", 7, "Sword"),
        ("Resistance", 1, "Fire_Gem"),
        ("Damage_Percent_Bonus_Against_Dot_Type", 4, "Poison"),
    ],
)
def test_generated_affix_prefers_the_parameter_specific_description(
    affix_data, capsys, attribute, parameter, label
) -> None:
    affix_data.strings("AttributeDescriptions", **{attribute: "generic text", f"{attribute}#{label}": "specific text"})
    write_affix(affix_data, "Example", (attribute, parameter))

    generate_affixes(affix_data.root)

    text = "generic text" if label is None else "specific text"
    assert affix_data.generated("affixes") == {text.replace(" ", "_"): text}
    assert ("rules not set" in capsys.readouterr().out) is (label is None)


def test_generated_affix_joins_distinct_attributes_and_fills_bleed_formulas(affix_data) -> None:
    affix_data.strings(
        "AttributeDescriptions",
        On_Hit_Vulnerable_Proc="[x] Chance",
        Armor=" and Armor",
        Weapon_On_Hit_Percent_Bleed_Proc_Chance_Combined="{VALUE1} Bleed {VALUE2} Damage",
    )
    write_affix(
        affix_data, "Vulnerable", ("On_Hit_Vulnerable_Proc_Chance", 0), ("On_Hit_Vulnerable_Proc_Duration_Seconds", 0)
    )
    write_affix(affix_data, "Joined", ("On_Hit_Vulnerable_Proc", 0), ("Armor", 0))
    write_affix(
        affix_data,
        "Bleed",
        ("Weapon_On_Hit_Percent_Bleed_Proc_Chance", 0),
        ("Weapon_On_Hit_Percent_Bleed_Proc_Damage", 0),
    )

    generate_affixes(affix_data.root)

    assert set(affix_data.generated("affixes").values()) == {"chance", "chance and armor", "bleed damage"}


def test_generated_affixes_split_talismans_and_skip_unused_definitions(affix_data, capsys) -> None:
    affix_data.strings("AttributeDescriptions", Armor="Armor")
    for name in ("zz_Old", "S1_Resistance_Dual_Fire", "2HStaff_Unique_AF_001_Int_Decrease"):
        write_affix(affix_data, name, ("Armor", 0))
    write_affix(affix_data, "Legendary", ("Armor", 0), magic_type=1)
    write_affix(affix_data, "Unknown", ("Missing", 0))
    write_affix(affix_data, "Talisman_SealAffix_A", magic_type=1)
    affix_data.strings("Affix_Talisman_SealAffix_A", Desc="Seal Power")
    write_affix(affix_data, "Talisman_SealAffix_B", magic_type=1)
    write_affix(affix_data, "Talisman_SealAffix_C", magic_type=1)
    affix_data.strings("Affix_Talisman_SealAffix_C", Desc="While Bravery Charm Equipped Heal")
    write_affix(affix_data, "Talisman_Charm_A")
    affix_data.strings("Affix_Talisman_Charm_A", Desc="Charm Power")
    write_affix(affix_data, "Talisman_Charm_B", ("Armor", 0))

    assert generate_affixes(affix_data.root) == 10

    assert affix_data.generated("affixes") == {}
    assert affix_data.generated("seals_affixes") == {"seal_power": "seal power"}
    assert affix_data.generated("charms_affixes") == {
        "armor": "armor",
        "charm_power": "charm power",
        "to_all_skills": "to all skills",
    }
    assert "WARNING: (Unknown) Localisation id Missing not found." in capsys.readouterr().out


def test_missing_power_name_keeps_the_placeholder_and_warns(affix_data, capsys) -> None:
    affix_data.write("base/CoreTOC.dat.json", {"29": {"42": "Absent"}, "116": {}})
    affix_data.strings("AttributeDescriptions", Skill_Rank_Bonus="Ranks of {VALUE1}")
    write_affix(affix_data, "Example", ("Skill_Rank_Bonus", 42))

    generate_affixes(affix_data.root)

    assert affix_data.generated("affixes") == {"ranks_of": "ranks of"}
    assert "Power_Absent.stl.json in d4data" in capsys.readouterr().out


def test_replace_numeric_value_placeholders_removes_formatting_tokens() -> None:
    assert replace_numeric_value_placeholders("+{VALUE1} {c_number}{VALUE2}%{/c}{d}|2") == "+# #% "


def test_set_tagged_seal_affix_normalises_with_set_name() -> None:
    description = "{c_set}Arms of Arreat{/c}: +{c_number}[Affix_Flat_Value_1]{/c} maximum Resolve"

    assert normalise_affix_description(description) == (
        "arms_of_arreat_maximum_resolve",
        "arms of arreat maximum resolve",
    )


@pytest.mark.parametrize(
    ("key", "excluded"),
    [
        ("when_you_gain_a_stack_of_stoicism_gain_damage_for_second", True),
        ("while_at_least_might_charms_equipped_all_your_damage_bonuses_are_equal", True),
        ("while_bravery_charm_equipped_every_critical_strike_grants_you_critical_strike_damage", True),
        ("while_in_a_feral_rage_your_werewolf_skills_gain_attack_speed", True),
        ("charm_slot", False),
    ],
)
def test_seal_affixes_that_describe_charm_set_powers_are_excluded(key, excluded) -> None:
    assert is_excluded_seal_affix(key) is excluded
