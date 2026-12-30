import json
from typing import TYPE_CHECKING

import pytest
from selenium.webdriver.support.wait import WebDriverWait

from src.game_data import ItemRarity, ItemType
from src.importing import ImportOptions, ImportRequest, ImportSourceError
from src.importing.infinitybuilds import (
    InfinityBuildsError,
    InfinityBuildsParagonCatalog,
    fetch_variants_infinitybuilds,
    import_infinitybuilds,
)
from src.profiles import ProfileDocumentStore

if TYPE_CHECKING:
    from pathlib import Path
    from unittest.mock import Mock

    from src.importing import ImportResult
    from src.type_aliases import JsonObject, JsonValue

URL = "https://infinitybuilds.gg/en/builds/example"


def _gear_piece(slot: str, item_id: str, *affix_ids: str, **fields: JsonValue) -> JsonObject:
    affixes: list[JsonObject] = [{"affixId": affix_id, "value": 100} for affix_id in affix_ids]
    return {"slot": slot, "itemId": item_id, "affixes": affixes} | fields


def _item(item_id: str, label: str, rarity: str, slot: str, source_id: str = "") -> JsonObject:
    return {"id": item_id, "sourceId": source_id or f"{label}.itm", "label": label, "rarity": rarity, "slot": slot}


class Page:
    def __init__(self, mocker) -> None:
        self.driver = mocker.Mock()
        self.catalog: dict[str, list[JsonObject]] = {
            "items": [],
            "aspects": [],
            "affixes": [
                {"id": "affix-armor", "label": "Armor"},
                {"id": "affix-damage", "label": "Damage"},
                {"id": "affix-strength", "label": "Strength"},
            ],
        }
        self.get_json: Mock = mocker.patch(
            "src.importing.infinitybuilds.extraction.get_json_in_browser",
            return_value={"dataset": {"gear": self.catalog}},
        )
        mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=self.driver)

    def show(self, class_id: str, *variants: JsonObject) -> None:
        payload = json.dumps({"classId": class_id, "variants": variants}, separators=(",", ":"))
        script = f"self.__next_f.push([1,{json.dumps(payload)}])"
        self.driver.page_source = f"<html><title>Title | InfinityBuilds</title><script>{script}</script></html>"

    def run(self, options: ImportOptions | None = None) -> ImportResult:
        result = import_infinitybuilds(
            ImportRequest(URL, options=options or ImportOptions(import_greater_affixes=True))
        )
        assert result is not None
        return result


@pytest.fixture
def page(mock_ini_loader, mocker) -> Page:
    return Page(mocker)


def test_foreign_urls_are_rejected(page) -> None:
    request = ImportRequest("https://example.invalid/build")

    assert import_infinitybuilds(request) is None
    assert fetch_variants_infinitybuilds(request) == []


def test_fetch_variants_assigns_fallback_ids_after_skipping_empty_variants(page) -> None:
    page.show("barbarian", {"name": "Empty", "gear": []}, {"name": "Unnamed", "gear": [_gear_piece("chest", "item-1")]})

    assert [(variant.id, variant.name) for variant in fetch_variants_infinitybuilds(ImportRequest(URL))] == [
        ("0", "Unnamed")
    ]


@pytest.mark.parametrize("importer", [fetch_variants_infinitybuilds, import_infinitybuilds])
@pytest.mark.parametrize(
    ("page_source", "message"),
    [
        (
            '<html><body><h1 data-translate="block_headline">Sorry, you have been blocked</h1></body></html>',
            "Cloudflare blocked access to InfinityBuilds",
        ),
        (
            "<title>Just a moment...</title><script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script>",
            "InfinityBuilds stayed on a Cloudflare security check",
        ),
    ],
)
def test_cloudflare_access_failures_are_reported(page, importer, page_source, message, mocker) -> None:
    page.driver.page_source = page_source
    mocker.patch("src.importing.web.WebDriverWait", side_effect=lambda driver, _timeout: WebDriverWait(driver, 0))

    with pytest.raises(ImportSourceError, match=message):
        importer(ImportRequest(URL))


@pytest.mark.parametrize(
    ("class_id", "gear", "message"),
    [("barbarian", [], "No gear found"), ("", [_gear_piece("chest", "item-1")], "No class name found")],
)
def test_incomplete_builds_are_reported(page, class_id: str, gear: list[JsonObject], message: str) -> None:
    page.show(class_id, {"gear": gear})

    with pytest.raises(InfinityBuildsError, match=message):
        page.run()


def test_pages_without_build_data_are_reported(page) -> None:
    page.driver.page_source = "<html><script>classId variants</script></html>"

    assert fetch_variants_infinitybuilds(ImportRequest(URL)) == []
    with pytest.raises(InfinityBuildsError, match="No build data found"):
        page.run()


def test_import_continues_without_paragon_catalog_and_unusable_gear(page, profile_store, mocker, caplog) -> None:
    mocker.patch(
        "src.importing.infinitybuilds.adapter.fetch_infinitybuilds_paragon_catalog", side_effect=ConnectionError
    )
    page.catalog["items"] = [
        _item("item-ring", "Ring", "legendary", "Ring"),
        _item("item-new", "New", "legendary", "New Slot"),
    ]
    page.catalog["aspects"] = [{"id": "aspect-new", "label": "Aspect of the Unreleased"}]
    page.show(
        "rogue",
        {
            "gear": [
                _gear_piece("helm", "item-missing"),
                _gear_piece("ring1", "item-ring", aspectId="aspect-new"),
                _gear_piece("new", "item-new", "affix-armor"),
            ]
        },
    )

    [entry] = page.run(ImportOptions(export_paragon=True)).profile.affixes

    assert entry.root["Item"].item_type == []
    for message in (
        "skipping paragon export",
        "Skipping helm because no item name was resolved",
        "'Aspect of the Unreleased' that is not in our aspect data",
        "Skipping ring1 because it had no supported affixes",
        "Couldn't match item_type for slot 'New Slot'",
    ):
        assert message in caplog.text


def test_import_saves_one_profile_per_variant_and_resolves_gear_once(page, profile_store, mocker) -> None:
    mocker.patch(
        "src.importing.infinitybuilds.adapter.fetch_infinitybuilds_paragon_catalog",
        return_value=InfinityBuildsParagonCatalog(board_labels={}, glyph_labels={}),
    )
    page.catalog["items"] = [
        _item("item-chest-1", "Item One", "legendary", "Chest Armor"),
        _item("item-chest-2", "Item Two", "legendary", "Chest Armor"),
    ]
    page.show(
        "barbarian",
        {
            "id": "v-1",
            "name": "One",
            "gear": [_gear_piece("chest", "item-chest-1", "affix-armor")],
            "paragon": {"activeNodes": ["paragon-board::paragon-unknown-99::0"]},
        },
        {"id": "v-2", "name": "Two", "gear": [_gear_piece("chest", "item-chest-2", "affix-armor")]},
    )

    result = page.run(ImportOptions(export_paragon=True))

    assert result.source_name == "infinitybuilds"
    assert result.selected_variant == "One"
    assert result.saved_file_names == ("infinitybuilds_barbarian_title_one", "infinitybuilds_barbarian_title_two")
    assert result.paragon is not None
    page.get_json.assert_called_once()
    assert "itemIds=item-chest-1%2Citem-chest-2" in page.get_json.call_args.args[1]
    assert profile_store.save_new.call_count == 2


def test_import_maps_gear_and_aspect_upgrades(page, profile_store) -> None:
    page.catalog["items"] = [
        _item("item-chest", "Warlord Leg Plates", "legendary", "Chest Armor"),
        _item("item-helm-unique", "Tuskhelm of Joritz the Mighty", "unique", "Helm"),
        _item("item-tome", "Tome", "mythic", "Tome (Off-Hand)"),
    ]
    page.catalog["aspects"] = [{"id": "aspect-channeling", "label": "Aspect of Channeling"}]
    page.show(
        "sorcerer",
        {
            "name": "Main",
            "gear": [
                _gear_piece("chest", "item-chest", "affix-strength", "affix-armor", aspectId="aspect-12-channeling"),
                _gear_piece("helm", "item-helm-unique"),
                _gear_piece("offhand", "item-tome", "affix-armor"),
            ],
        },
    )

    profile = page.run().profile

    assert profile.aspect_upgrades == ["of_channeling"]
    filters = {name: item_filter for entry in profile.affixes for name, item_filter in entry.root.items()}
    assert filters.keys() == {"ChestArmor", "Helm", "Tome"}
    assert [affix.name for affix in filters["ChestArmor"].affix_pool[0].count] == ["armor", "strength"]
    assert filters["Helm"].unique_aspect[0].name == "tuskhelm_of_joritz_the_mighty"
    assert filters["Helm"].affix_pool == []
    assert filters["Tome"].item_type == [ItemType.Tome]


def test_import_keeps_supported_affixes_of_runewords(page, profile_store, caplog) -> None:
    page.catalog["items"] = [_item("item-runeword-spirit-dagger-itm", "Spirit", "unique", "Dagger")]
    page.show(
        "rogue",
        {"gear": [_gear_piece("mainhand", "item-runeword-spirit-dagger-itm", "affix-damage", "affix-unsupported")]},
    )

    [entry] = page.run().profile.affixes

    assert entry.root["Dagger"].unique_aspect == []
    assert [affix.name for affix in entry.root["Dagger"].affix_pool[0].count] == ["damage"]
    assert "Skipping unsupported runeword unique aspect" in caplog.text


def test_import_with_unknown_unique_does_not_overwrite_an_existing_profile(
    page, mocker, caplog, tmp_path: Path
) -> None:
    store = ProfileDocumentStore(profiles_dir=tmp_path, full_dump=False)
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=store)
    original_profile = tmp_path / "Cow_King.yaml"
    original_contents = "AspectUpgrades: [accelerating]\n"
    original_profile.write_text(original_contents, encoding="utf-8")
    page.catalog["items"] = [
        _item("item-unknown-helm", "Mythic Helm Of The Unreleased Season", "mythic", "Helm"),
        _item("item-known-ring", "Stone of Jordan", "unique", "Ring"),
    ]
    page.show(
        "necromancer",
        {"gear": [_gear_piece("helm", "item-unknown-helm", "affix-damage"), _gear_piece("ring2", "item-known-ring")]},
    )

    result = page.run(ImportOptions(custom_file_name="Cow King"))

    assert result.saved_file_name == "Cow_King_2"
    assert original_profile.read_text(encoding="utf-8") == original_contents
    assert store.load(tmp_path / "Cow_King_2.yaml").profile.affixes == result.profile.affixes
    filters = {name: item_filter for entry in result.profile.affixes for name, item_filter in entry.root.items()}
    assert filters["Helm"].unique_aspect == []
    assert filters["Helm"].affix_pool[0].count[0].name == "damage"
    assert filters["Ring"].unique_aspect[0].name == "stone_of_jordan"
    assert "Unknown unique aspect" in caplog.text


def test_import_maps_talisman_charms_and_seal(page, profile_store) -> None:
    page.catalog["items"] = [
        _item("item-chest", "Chest", "legendary", "Chest Armor"),
        _item("item-charm-set", "Mlor of Sescheron's Fury", "normal", "Charm", "Talisman_Charm_Set_Barb_01_03.itm"),
        _item("item-charm-unique", "Endurant Faith", "unique", "Charm", "Talisman_Charm_Unique_Gloves.itm"),
        _item("item-seal", "Legendary Horadric Seal", "legendary", "Horadric Seal"),
        _item("item-seal-normal", "Horadric Seal", "normal", "Horadric Seal"),
    ]
    page.catalog["affixes"].append({"id": "affix-all-stats", "label": "All Stats"})
    gear = [_gear_piece("chest", "item-chest", "affix-armor")]
    page.show(
        "barbarian",
        {
            "gear": gear,
            "talisman": {
                "seal": "item-1128-seal",
                "sealAffixes": [None, "affix-damage"],
                "sealAffixValues": [None, None],
                "sealAffixGreater": [],
                "charms": ["Talisman_Charm_Set_Barb_01_03", "Talisman_Charm_Unique_Gloves"],
                "charmAffixes": [["affix-all-stats", None], [None, None]],
                "charmAffixValues": [[100, None], [None, None]],
                "charmAffixGreater": [[True, None], [None, None]],
            },
        },
        {"gear": gear, "talisman": {"seal": "item-seal-normal"}},
    )

    page.run()

    first, second = (call.kwargs["profile"] for call in profile_store.save_new.call_args_list)
    charms = [charm for group in first.charms for charm in group.root.values()]
    set_charm = next(charm for charm in charms if charm.set)
    assert set_charm.set == ["sescherons_fury"]
    assert [(affix.name, affix.want_greater) for affix in set_charm.affix_pool[0].count] == [("all_stats", True)]
    assert set_charm.rarities == [ItemRarity.Common]
    assert [charm.unique_aspect[0].name for charm in charms if charm.unique_aspect] == ["endurant_faith"]
    [seal] = [seal for group in first.seals for seal in group.root.values()]
    assert seal.rarities == [ItemRarity.Legendary]
    assert [affix.name for affix in seal.affix_pool[0].count] == ["damage"]
    assert not second.seals


@pytest.mark.parametrize(("rarity", "expected"), [("", []), ("rare", [[ItemRarity.Rare]])])
def test_charm_without_any_criteria_is_skipped(page, profile_store, rarity, expected) -> None:
    page.catalog["items"] = [
        _item("item-chest", "Chest", "legendary", "Chest Armor"),
        _item("item-charm", "Fer of the Unreleased Set", rarity, "Charm", "Talisman_Charm.itm"),
    ]
    gear = [_gear_piece("chest", "item-chest", "affix-armor")]
    talisman = {"charms": ["Talisman_Charm"], "charmAffixes": [[]], "charmAffixValues": [[]], "charmAffixGreater": [[]]}
    page.show("barbarian", {"gear": gear, "talisman": talisman})

    charms = [charm for group in page.run().profile.charms for charm in group.root.values()]
    assert [charm.rarities for charm in charms] == expected
