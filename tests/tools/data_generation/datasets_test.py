from src.tools.data_generation import datasets
from src.tools.data_generation.datasets import generate_aspects, generate_sets, generate_sigils, generate_uniques, main


def test_main_reports_stages_and_writes_tributes_and_item_types(d4data, monkeypatch, capsys) -> None:
    d4data.strings("Item_Test_TributeKeySigil_1", Name="Tribute of Ascendance (Resolute)")
    for item_type, name in (
        ("Axe", "hand axe"),
        ("Axe_Berserker_Axe", "berserker axe"),
        ("Sword", "sword"),
        ("Sword_Phase_Blade", "phase blade"),
        ("Helm", "[ms]Helm"),
        ("Gem", "gem"),
    ):
        d4data.strings(f"ItemType_{item_type}", Name=name)
    for stage in ("aspects", "uniques", "sets", "sigils", "affixes"):
        monkeypatch.setattr(datasets, f"generate_{stage}", lambda _: 7)

    main(d4data.root)

    output = capsys.readouterr().out
    assert "START aspects" in output
    for stage, count in (("aspects", 7), ("tributes", 1), ("item_types", 6), ("affixes", 7)):
        assert f"FINISH {stage}: {count} files, elapsed=" in output
    assert d4data.generated("tributes") == {"tribute_of_ascendance_resolute": "tribute of ascendance (resolute)"}
    assert d4data.generated("item_types") == {
        "Axe": "axe",
        "Helm": "helm",
        "Incense": "custom type incense",
        "Material": "custom type material",
        "Sigil": "custom type sigil",
        "Sword": "sword",
    }


def test_generate_uniques_selects_items_and_keeps_the_highest_inherent_count(d4data) -> None:
    d4data.write("base/meta/Affix/Indestructible.aff.json", {"ptItemAffixAttributes": [{}]})
    d4data.item("2HSword_Unique_Generic_001", "The Grandfather", "Sword", inherents=1)
    d4data.item("Talisman_Charm_Unique_2HSword", "The Grandfather", "Charm", forced=False)
    d4data.item("Runeword_Enigma", "Enigma", "ChestArmor")
    d4data.item("Runeword_Grief", "Grief", "Sword_Phase_Blade", inherents=1)
    d4data.item("S15_Charm_Unique_Annihilus", "Annihilus", "HoradricSeal", forced=False)
    d4data.item("OWCSMP_Crown", "The Cow King's Crown", "Helm", magic_type=4)
    d4data.item("Placeholder_Unique", "[PH] Placeholder Unique", "Sword")
    d4data.item("Ignored_Unique", "Halo", "Helm")
    d4data.item("S10_Unique", "Old", "Helm")
    d4data.item("Unforced_Unique", "Unforced", "Helm", forced=False)
    d4data.item("Gem_Unique", "Gem", "Gem")
    d4data.item("Helm_Legendary_Generic", "Helm of Legends", "Helm", magic_type=1)

    assert generate_uniques(d4data.root) == 11

    assert d4data.generated("uniques") == {
        "annihilus": {"num_inherents": 0},
        "enigma": {"num_inherents": 0},
        "grief": {"num_inherents": 1},
        "the_cow_kings_crown": {"num_inherents": 0},
        "the_grandfather": {"num_inherents": 1},
    }


def test_generate_uniques_counts_evade_movement_speed_without_its_affix_file(d4data) -> None:
    d4data.item("Boots_Unique", "Boots", "Boots")
    d4data.write(
        "base/meta/Item/Boots_Unique.itm.json",
        {
            "snoItemType": {"name": "Boots"},
            "eMagicType": 0,
            "arForcedAffixes": [{}],
            "arInherentAffixes": [{"name": "UNIQUE_INHERENT_Evade_MovementSpeed_1"}],
        },
    )

    generate_uniques(d4data.root)

    assert d4data.generated("uniques") == {"boots": {"num_inherents": 1}}


def test_generate_aspects_skips_unusable_definitions(d4data) -> None:
    for aspect in ("Present", "Missing", "Placeholder", "Axe Bad Data"):
        d4data.write(f"base/meta/Aspect/{aspect}.asp.json", {"snoAffix": {"name": f"legendary_{aspect}"}})
    d4data.strings("Affix_legendary_Present", Name="Aspect of Presence")
    d4data.strings("Affix_legendary_Placeholder", Name="(PH) Aspect")
    d4data.strings("Affix_legendary_Axe Bad Data", Name="Bad")

    assert generate_aspects(d4data.root) == 4
    assert d4data.generated("aspects") == ["aspect_of_presence"]


def test_generate_sets_lists_each_charm_set_once(d4data) -> None:
    d4data.strings("SetItemBonus_Den", Name="Might of the Den Mother")
    for name, item_type, bonus in (
        ("A", "Charm", {"name": "Den"}),
        ("B", "Charm", {"name": "Den"}),
        ("C", "Charm", None),
        ("D", "HoradricSeal", {"name": "Den"}),
    ):
        d4data.write(
            f"base/meta/Item/Talisman_Charm_{name}.itm.json",
            {"snoItemType": {"name": item_type}, "snoSetItemBonus": bonus},
        )

    assert generate_sets(d4data.root) == 4
    assert d4data.generated("sets") == ["might_of_the_den_mother"]


def test_generate_sigils_groups_affixes_and_reads_rarity_colors(d4data, capsys) -> None:
    for world in ("DGN_Vault", "DGN_Missing"):
        d4data.write(f"base/meta/World/{world}.wrl.json", {})
    d4data.strings("World_DGN_Vault", Name="Vault of the Forsaken")
    for affix in ("Minor_Fire", "Major_Boss", "Major_Missing", "Other_Skipped"):
        d4data.write(f"base/meta/DungeonAffix/{affix}.dax.json", {})
    d4data.strings(
        "DungeonAffix_Minor_Fire", AffixName="{c_rare}Fire's Rage{/c}", AffixDesc="Deals {c_number}5%{/c} More"
    )
    d4data.strings("DungeonAffix_Major_Boss", AffixName="Boss", AffixDesc="Appears")

    assert generate_sigils(d4data.root) == 6

    assert d4data.generated("sigils") == {
        "dungeons": {"vault_of_the_forsaken": "vault of the forsaken"},
        "major": {"boss": "boss appears"},
        "minor": {"fires_rage": "fires rage deals more"},
        "positive": {"ruptures": "ruptures close ruptures here to access the deathtoll chambers"},
        "rarities": {"fires_rage": "Rare"},
    }
    assert capsys.readouterr().out.count("WARNING: Could not find file named") == 2
