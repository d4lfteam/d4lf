import json
from pathlib import Path

import pytest
from pydantic_core import to_jsonable_python

from src.game_data import ItemRarity, ItemType
from src.item import AffixType, Aspect, Item
from src.perception import parse_item_text

DATA = Path(__file__).parents[1] / "data"


@pytest.mark.parametrize("path", sorted(DATA.glob("parser_*.json")), ids=lambda path: path.stem)
def test_captured_tts_cases(path: Path) -> None:
    for case in json.loads(path.read_bytes()):
        assert to_jsonable_python(parse_item_text(case["input"])) == case["expected"]


@pytest.mark.parametrize(
    "lines",
    [
        ["SELECT ALL", "Checkbox Disabled", "Item Power Range", "Left mouse button"],
        ["FILTERS", *("Checkbox Disabled",) * 12, "Search", "Chest 7", "Consumables", "Stash", "Left mouse button"],
    ],
)
def test_menu_text_is_not_an_item(lines) -> None:
    assert parse_item_text(lines) is None


@pytest.mark.parametrize(
    ("title", "metadata", "expected"),
    [
        ("GREATER MATERIALS CACHE", "Legendary Cache", Item(item_type=ItemType.Cache)),
        ("MALIGNANT HEART", "Legendary Boss Key", Item(item_type=ItemType.LairBossKey)),
        (
            "INFERNAL HORDES COMPASS (31)",
            "Legendary Infernal Hordes Compass",
            Item(item_type=ItemType.Compass, rarity=ItemRarity.Common),
        ),
        ("WHISPERING KEY", "Opens a Silent Chest", Item(item_type=ItemType.Consumable)),
        ("BAC", "Rare Rune of Ritual", Item(item_type=ItemType.Rune, rarity=ItemRarity.Rare)),
        ("ELIXIR OF FORTITUDE", "Magic Elixir", Item(item_type=ItemType.Elixir, rarity=ItemRarity.Magic)),
        ("WINGS", "Cosmetic Back Trophy", Item(item_type=ItemType.Cosmetic, cosmetic_upgrade=True)),
    ],
)
def test_items_without_affixes_keep_their_original_name(title, metadata, expected) -> None:
    item = parse_item_text([title, metadata])

    assert item is not None
    assert item == expected
    assert item.original_name == title


def test_crafting_screen_is_not_a_sigil() -> None:
    assert parse_item_text(["Nightmare Sigil is used to craft", "Materials"]) is None


def test_unknown_unique_asks_for_a_bug_report() -> None:
    with pytest.raises(IndexError, match=r"Unrecognized unique not_in_the_catalog\..*report a bug"):
        parse_item_text(["NOT IN THE CATALOG", "Unique Helm", "900 Item Power"])


@pytest.mark.parametrize(
    ("title", "kind", "name_line"),
    [("Escalation Sigil", ItemType.EscalationSigil, 3), ("Nightmare Sigil", ItemType.Sigil, 2)],
)
def test_sigil_without_an_affix_heading_uses_fixed_positions(title, kind, name_line, caplog) -> None:
    lines = [title, "Dungeon", "", "", "Horadric Strongroom", "Description", "Hellbound Elites"]
    lines[name_line] = "Beast Graveyard in Nahantu"

    item = parse_item_text(lines)

    assert item is not None
    assert (item.item_type, item.name) == (kind, "beast_graveyard")
    assert [affix.name for affix in item.affixes] == ["horadric_strongroom", "hellbound_elites"]
    assert "Could not find string AFFIXES" in caplog.text


def test_legendary_horadric_seal_parses_item_power_charm_slots_as_inherent() -> None:
    item_text = [
        "SHIELDING HORADRIC SEAL OF ILL-TEMPERANCE",
        "Legendary Horadric Seal",
        "850 Item Power",
        "Unlocks 5 Charm Slots",
        "+11.6% Barrier Generation [8.0 - 12.0]% (+11.6%)",
        "Sescherons Fury:. +9% [8 - 11]% Fury Generation",
        "Berserkers Crucible:. Lucky Hit: Up to a 7% [7 - 9]% chance to Become Berserking",
        "Properties lost when equipped:",
        "Unlocks 1 Charm Slots",
        "18.0%[x] Critical Strike Damage",
        "Seal Power",
        "Seal Power",
        "Requires Level 50. Lord of Hatred Item",
        "Sell Value: 13,386,186 Gold",
        "Right mouse button",
    ]

    item = parse_item_text(item_text)

    assert item is not None
    assert [(affix.name, affix.text, affix.value, affix.type) for affix in item.inherent] == [
        ("charm_slot", "Unlocks 5 Charm Slots", 5.0, AffixType.inherent)
    ]
    assert [affix.name for affix in item.affixes] == [
        "barrier_generation",
        "sescherons_fury_fury_generation",
        "berserkers_crucible_lucky_hit_up_to_a_chance_to_become_berserking",
    ]


def test_unique_helm_with_armory_loadout_has_five_affixes_and_one_aspect() -> None:
    item_text = [
        "GODSLAYER CROWN",
        "Ancestral Unique Helm",
        "900 Item Power",
        "25 ( +25) Quality",
        "Armory Loadout",
        "2,004 Armor",
        "+128 Dexterity +[100 - 121]",
        "+1,754 Maximum Life [1,226 - 1,450]",
        "+35 Maximum Resource [15 - 20]",
        "+1,348 Armor [981 - 1,225]",
        "+3,000 Armor",
        "When you attempt to Incapacitate an enemy, you mark them and all surrounding enemies, pulling them in and dealing 7.5%[x] [7.5 - 10.0]% increased damage to them.",
        "CirMot (300/150) - Lethargic Shadow",
        "Cast 5 Skills then become exhausted for 3 seconds. (1 time). Gain 2 shadows, from the Rogues Dark Shroud Skill, reducing damage taken per shadow. . (Overflow: Gain Multiple Shadows)",
        "The Sahptev faithful believe in a thousand and one gods. If it takes me as many lifetimes, I will find and kill them all.. - Gaspar Stilbian, Veradani Outcast",
        "Requires Level 70. Account Bound. Unique Equipped. Vessel of Hatred Item",
        "Crafted",
        "Sell Value: 114,593 Gold",
        "Durability: 100/100. Tempers: 1/4",
        "Right mouse button",
    ]

    item = parse_item_text(item_text)

    assert item is not None
    assert [affix.text for affix in item.affixes] == item_text[6:11]
    assert [(affix.name, affix.value, affix.min_value, affix.max_value, affix.type) for affix in item.affixes] == [
        ("dexterity", 128.0, 100.0, 121.0, AffixType.normal),
        ("maximum_life", 1754.0, 1226.0, 1450.0, AffixType.normal),
        ("maximum_resource", 35.0, 15.0, 20.0, AffixType.normal),
        ("armor", 1348.0, 981.0, 1225.0, AffixType.normal),
        ("armor", 3000.0, None, None, AffixType.greater),
    ]
    assert item.aspect == Aspect(name="godslayer_crown", min_value=7.5, max_value=10.0, text=item_text[11], value=7.5)


def test_unique_grief_phase_blade_parses_as_sword() -> None:
    item_text = [
        "GRIEF",
        "Ancestral Unique Phase Blade",
        "900 Item Power",
        "25 ( +25) Quality",
        "Armory Loadout",
        "EthTirLoMalRal",
        "2,536 Damage Per Second (+2536)",
        "[1,653 - 1,729] Damage per Hit",
        "1.50 Attacks per Second (Very Fast)",
        "Indestructible",
        "+1,461 Weapon Damage [750 - 1,000]",
        "+40.0% Attack Speed [30.0 - 40.0]%",
        "+25.0% Deadly Strike Chance [20.0]%",
        "x31% Damage Over Time Multiplier [15 - 30]%",
        "+2 Primary Resource On Kill [2]",
        "+75% Damage Over Time",
        "Your direct damage inflicts 40% bonus Poisoning damage over 5 seconds.",
        "x24% Poison Damage Multiplier",
        "Requires Level 70. Account Bound. Unique Equipped. Lord of Hatred Item",
        "Seasonal Item",
        "Sell Value: 205,915 Gold",
        "Durability: Indestructible. Tempers: 1/4",
        "Right mouse button",
    ]

    item = parse_item_text(item_text)

    assert item is not None
    assert item.item_type == ItemType.Sword
    assert item.name == "grief"
    assert item.power == 900
    assert item.aspect is not None
    assert item.aspect.name == "grief"
    affix_names = {affix.name for affix in item.affixes}
    assert {"weapon_damage", "attack_speed", "deadly_strike_chance", "damage_over_time_multiplier"} <= affix_names


def test_sigil_rarity_is_derived_from_tts_affixes() -> None:
    item_text = [
        "Nightmare Sigil",
        "Transform this dungeon into. aNightmare Dungeon",
        "Beast Graveyard in Nahantu",
        "DUNGEON AFFIXES",
        "Horadric Strongroom",
        "This place will always contain a Horadric Strongroom.",
        "Hellbound Elites",
        "Elite monsters have the Hellbound affix and deal 20% more damage.",
        "Account Bound. Vessel of Hatred Item",
        "Sell Value: 1 Gold",
        "Right mouse button",
    ]

    item = parse_item_text(item_text)

    assert item is not None
    assert item.item_type == ItemType.Sigil
    assert item.name == "beast_graveyard"
    assert [affix.name for affix in item.affixes] == ["horadric_strongroom", "hellbound_elites"]
    assert item.rarity == ItemRarity.Rare
