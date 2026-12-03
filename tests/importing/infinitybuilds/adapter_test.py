import json
import typing
from types import SimpleNamespace

import pytest
from selenium.webdriver.support.wait import WebDriverWait

from src.game_data import GameCatalog, ItemType
from src.importing import FilenamePart, ImportOptions, ImportRequest
from src.importing.infinitybuilds import (
    InfinityBuildsError,
    InfinityBuildsParagonCatalog,
    fetch_variants_infinitybuilds,
    import_infinitybuilds,
)

if typing.TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pytest_mock import MockerFixture
    from selenium.webdriver.remote.webelement import WebElement

    from src.type_aliases import JsonValue


class _ImportDriver:
    page_source: str

    def __init__(self, page_source: str) -> None:
        self.page_source = page_source

    def get(self, _url: str) -> None:
        return None

    def find_element(self, *_args, **_kwargs) -> WebElement:
        return typing.cast("WebElement", object())

    def quit(self) -> None:
        return None


def _request(
    *,
    url: str,
    import_charms: bool = True,
    import_seals: bool = True,
    custom_file_name: str | None = None,
    export_paragon: bool = False,
    filename_parts: tuple[FilenamePart, ...] = (FilenamePart.SOURCE, FilenamePart.VARIANT),
    multi_build: bool = False,
) -> ImportRequest:
    return ImportRequest(
        url=url,
        options=ImportOptions(
            import_aspect_upgrades=True,
            import_charms=import_charms,
            import_seals=import_seals,
            import_greater_affixes=True,
            require_greater_affixes=False,
            add_to_profiles=False,
            custom_file_name=custom_file_name,
            filename_parts=filename_parts,
            export_paragon=export_paragon,
            multi_build=multi_build,
        ),
    )


def _gear_piece(slot: str, item_id: str, affix_ids: list[str]) -> dict[str, JsonValue]:
    return {
        "kind": "custom_legendary",
        "slot": slot,
        "itemId": item_id,
        "affixes": [{"affixId": value} for value in affix_ids],
    }


def _page_source(class_id: str, variants: Sequence[Mapping[str, JsonValue]]) -> str:
    payload = json.dumps({"classId": class_id, "variants": variants}, separators=(",", ":"))
    chunk = f"self.__next_f.push([1,{json.dumps(payload)}])"
    return f"<html><script>{chunk}</script></html>"


def test_fetch_variants_assigns_fallback_ids_after_skipping_empty_variants(mocker) -> None:
    driver = _ImportDriver(
        _page_source(
            "barbarian",
            [{"name": "Empty", "gear": []}, {"name": "Unnamed", "gear": [_gear_piece("chest", "item-chest-1", [])]}],
        )
    )

    mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
    variants = fetch_variants_infinitybuilds(ImportRequest("https://infinitybuilds.gg/en/builds/barbarian-example"))

    assert [(variant.id, variant.name) for variant in variants] == [("0", "Unnamed")]


@pytest.mark.parametrize("importer", [fetch_variants_infinitybuilds, import_infinitybuilds])
@pytest.mark.parametrize(
    ("page_source", "message"),
    [
        (
            '<html><body><h1 data-translate="block_headline">Sorry, you have been blocked</h1></body></html>',
            "Cloudflare blocked access to InfinityBuilds",
        ),
        (
            (
                "<html><head><title>Just a moment...</title></head><body>"
                '<script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script></body></html>'
            ),
            "InfinityBuilds stayed on a Cloudflare security check",
        ),
    ],
)
def test_infinitybuilds_reports_cloudflare_access_failures(importer, page_source, message, mocker) -> None:
    mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=_ImportDriver(page_source))
    mocker.patch("src.importing.web.WebDriverWait", side_effect=lambda driver, _timeout: WebDriverWait(driver, 0))

    with pytest.raises(InfinityBuildsError, match=message):
        importer(ImportRequest("https://infinitybuilds.gg/en/builds/barbarian-example"))


def test_import_infinitybuilds_saves_one_profile_per_variant_and_resolves_gear_once(
    mock_ini_loader, mocker: MockerFixture
) -> None:
    GameCatalog()
    variants = [
        {
            "id": "v-1",
            "name": "Variant One",
            "gear": [_gear_piece("chest", "item-chest-1", ["affix-armor"])],
            "paragon": {"slots": [], "glyphs": {}, "activeNodes": ["paragon-board::paragon-unknown-99::0"]},
        },
        {"id": "v-2", "name": "Variant Two", "gear": [_gear_piece("chest", "item-chest-2", ["affix-armor"])]},
    ]
    driver = _ImportDriver(_page_source("barbarian", variants))
    response = {
        "dataset": {
            "gear": {
                "items": [
                    {"id": "item-chest-1", "label": "Item One", "rarity": "legendary", "slot": "Chest Armor"},
                    {"id": "item-chest-2", "label": "Item Two", "rarity": "legendary", "slot": "Chest Armor"},
                ],
                "aspects": [],
                "affixes": [{"id": "affix-armor", "label": "Armor", "greaterAffixEligible": False}],
            }
        }
    }
    get_json_in_browser = mocker.patch(
        "src.importing.infinitybuilds.extraction.get_json_in_browser", return_value=response
    )
    mocker.patch(
        "src.importing.infinitybuilds.adapter.fetch_infinitybuilds_paragon_catalog",
        return_value=InfinityBuildsParagonCatalog(board_labels={}, glyph_labels={}),
    )
    profile_store = mocker.Mock()
    profile_store.save_new.side_effect = lambda **kwargs: SimpleNamespace(file_name=kwargs["file_name"])
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=profile_store)
    mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
    result = import_infinitybuilds(
        _request(url="https://infinitybuilds.gg/en/builds/barbarian-example", export_paragon=True)
    )
    assert result is not None
    assert result.source_name == "infinitybuilds"
    assert result.selected_variant == "Variant One"
    assert result.saved_file_names == ("infinitybuilds_variant_one", "infinitybuilds_variant_two")
    assert result.paragon is not None
    assert get_json_in_browser.call_count == 1
    assert "itemIds=item-chest-1%2Citem-chest-2" in get_json_in_browser.call_args[0][1]
    assert profile_store.save_new.call_count == 2


def test_import_infinitybuilds_skips_runeword_unique_aspect_but_keeps_supported_affixes(
    mock_ini_loader, mocker: MockerFixture, caplog
) -> None:
    GameCatalog()
    variants = [
        {
            "id": "v-1",
            "name": "Rain of Arrows",
            "gear": [
                _gear_piece("mainhand", "item-runeword-spirit-dagger-itm", ["affix-damage", "affix-unsupported"]),
                _gear_piece("helm", "item-unique-helm", []),
            ],
        }
    ]
    driver = _ImportDriver(_page_source("rogue", variants))
    response = {
        "dataset": {
            "gear": {
                "items": [
                    {"id": "item-runeword-spirit-dagger-itm", "label": "Spirit", "rarity": "unique", "slot": "Dagger"},
                    {"id": "item-unique-helm", "label": "Doombringer", "rarity": "unique", "slot": "Helm"},
                ],
                "aspects": [],
                "affixes": [{"id": "affix-damage", "label": "Damage", "greaterAffixEligible": False}],
            }
        }
    }
    mocker.patch("src.importing.infinitybuilds.extraction.get_json_in_browser", return_value=response)
    profile_store = mocker.Mock()
    profile_store.save_new.side_effect = lambda **kwargs: SimpleNamespace(file_name=kwargs["file_name"])
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=profile_store)

    with caplog.at_level("WARNING", logger="src.importing.infinitybuilds.adapter"):
        mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
        result = import_infinitybuilds(
            _request(url="https://infinitybuilds.gg/en/builds/virgories-rain-of-arrows-s15-rogue-LnwzHMu4qg")
        )

    assert result is not None
    filters = {next(iter(entry.root)): next(iter(entry.root.values())) for entry in result.profile.affixes}
    runeword_filter = filters["Dagger"]
    assert runeword_filter.unique_aspect == []
    assert runeword_filter.affix_pool[0].count[0].name == "damage"
    assert filters["Helm"].unique_aspect[0].name == "doombringer"
    assert "runeword" in caplog.text.lower()


def test_import_infinitybuilds_skips_unknown_unique_aspect_but_keeps_supported_affixes(
    mock_ini_loader, mocker: MockerFixture, caplog
) -> None:
    GameCatalog()
    variants = [
        {
            "id": "v-1",
            "name": "Leveling",
            "gear": [
                _gear_piece("helm", "item-unknown-unique-helm", ["affix-damage"]),
                _gear_piece("ring2", "item-known-unique-ring", []),
            ],
        }
    ]
    driver = _ImportDriver(_page_source("necromancer", variants))
    response = {
        "dataset": {
            "gear": {
                "items": [
                    {
                        "id": "item-unknown-unique-helm",
                        "label": "Mythic Helm Of The Unreleased Season",
                        "rarity": "mythic",
                        "slot": "Helm",
                    },
                    {"id": "item-known-unique-ring", "label": "Stone of Jordan", "rarity": "unique", "slot": "Ring"},
                ],
                "aspects": [],
                "affixes": [{"id": "affix-damage", "label": "Damage", "greaterAffixEligible": False}],
            }
        }
    }
    mocker.patch("src.importing.infinitybuilds.extraction.get_json_in_browser", return_value=response)
    profile_store = mocker.Mock()
    profile_store.save_new.side_effect = lambda **kwargs: SimpleNamespace(file_name=kwargs["file_name"])
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=profile_store)

    with caplog.at_level("WARNING", logger="src.importing.infinitybuilds.adapter"):
        mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
        result = import_infinitybuilds(_request(url="https://infinitybuilds.gg/en/builds/necromancer-cow-king-build"))

    assert result is not None
    filters = {next(iter(entry.root)): next(iter(entry.root.values())) for entry in result.profile.affixes}
    unknown_filter = filters["Helm"]
    assert unknown_filter.unique_aspect == []
    assert unknown_filter.affix_pool[0].count[0].name == "damage"
    known_uniques = [unique.name for item_filter in filters.values() for unique in item_filter.unique_aspect]
    assert known_uniques == ["stone_of_jordan"]
    assert "unknown unique aspect" in caplog.text.lower()


def test_import_infinitybuilds_imports_talisman_charms_and_seal(mock_ini_loader, mocker: MockerFixture) -> None:
    GameCatalog()
    variants = [
        {
            "id": "v-1",
            "name": "Main",
            "gear": [_gear_piece("chest", "item-chest", ["affix-armor"])],
            "talisman": {
                "seal": "item-1128-talisman-seal-qst-skovos-atanos-mephisto-itm",
                "charms": ["Talisman_Charm_Set_Barb_01_03", "Talisman_Charm_Unique_S05_BSK_Gloves_Unique_Generic_001"],
                "charmAffixes": [["affix-charm-all-stats", None], [None, None]],
                "charmAffixValues": [[100, None], [None, None]],
                "charmAffixGreater": [[False, None], [None, None]],
            },
        },
        {
            "id": "v-2",
            "name": "Leveling",
            "gear": [_gear_piece("chest", "item-chest", ["affix-armor"])],
            "talisman": "$undefined",
        },
    ]
    driver = _ImportDriver(_page_source("barbarian", variants))
    response = {
        "dataset": {
            "gear": {
                "items": [
                    {"id": "item-chest", "label": "Chest", "rarity": "legendary", "slot": "Chest Armor"},
                    {
                        "id": "item-talisman-charm-set-barb-01-03-itm",
                        "sourceId": "Talisman_Charm_Set_Barb_01_03.itm",
                        "label": "Mlor of Sescheron's Fury",
                        "rarity": "normal",
                        "slot": "Charm",
                    },
                    {
                        "id": "item-talisman-charm-unique-s05-bsk-gloves-unique-generic-001-itm",
                        "sourceId": "Talisman_Charm_Unique_S05_BSK_Gloves_Unique_Generic_001.itm",
                        "label": "Endurant Faith",
                        "rarity": "unique",
                        "slot": "Charm",
                    },
                    {
                        "id": "item-talisman-seal-qst-skovos-atanos-mephisto-itm",
                        "sourceId": "Talisman_Seal_QST_Skovos_Atanos_Mephisto.itm",
                        "label": "Legendary Horadric Seal",
                        "rarity": "legendary",
                        "slot": "Horadric Seal",
                    },
                ],
                "aspects": [],
                "affixes": [
                    {"id": "affix-armor", "label": "Armor", "greaterAffixEligible": False},
                    {"id": "affix-charm-all-stats", "label": "All Stats", "greaterAffixEligible": False},
                ],
            }
        }
    }
    get_json_in_browser = mocker.patch(
        "src.importing.infinitybuilds.extraction.get_json_in_browser", return_value=response
    )
    profile_store = mocker.Mock()
    profile_store.save_new.side_effect = lambda **kwargs: SimpleNamespace(file_name=kwargs["file_name"])
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=profile_store)

    mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
    result = import_infinitybuilds(_request(url="https://infinitybuilds.gg/en/builds/barbarian-example"))

    assert result is not None
    profile = result.profile
    charms = [charm for group in profile.charms for charm in group.root.values()]
    assert {charm.set[0] for charm in charms if charm.set} == {"sescherons_fury"}
    assert {charm.unique_aspect[0].name for charm in charms if charm.unique_aspect} == {"endurant_faith"}
    set_charm = next(charm for charm in charms if charm.set)
    assert set_charm.affix_pool[0].count[0].name == "all_stats"
    assert [rarity.value for rarity in set_charm.rarities] == ["common"]
    seals = [seal for group in profile.seals for seal in group.root.values()]
    assert len(seals) == 1
    assert [rarity.value for rarity in seals[0].rarities] == ["legendary"]
    called_url = get_json_in_browser.call_args.args[1]
    assert "Talisman_Charm_Set_Barb_01_03" in called_url
    assert "item-talisman-seal-qst-skovos-atanos-mephisto-itm" in called_url


def test_import_infinitybuilds_matches_item_type_for_qualified_slot(mock_ini_loader, mocker: MockerFixture) -> None:
    GameCatalog()
    variants = [{"id": "v-1", "name": "Tome", "gear": [_gear_piece("offhand", "item-tome", ["affix-armor"])]}]
    response = {
        "dataset": {
            "gear": {
                "items": [{"id": "item-tome", "label": "Tome", "rarity": "legendary", "slot": "Tome (Off-Hand)"}],
                "aspects": [],
                "affixes": [{"id": "affix-armor", "label": "Armor", "greaterAffixEligible": False}],
            }
        }
    }
    mocker.patch("src.importing.infinitybuilds.extraction.get_json_in_browser", return_value=response)
    profile_store = mocker.Mock()
    profile_store.save_new.side_effect = lambda **kwargs: SimpleNamespace(file_name=kwargs["file_name"])
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=profile_store)
    mocker.patch(
        "src.importing.web.setup_undetected_webdriver", return_value=_ImportDriver(_page_source("sorcerer", variants))
    )

    result = import_infinitybuilds(_request(url="https://infinitybuilds.gg/en/builds/sorcerer-example"))

    assert result is not None
    [item_filter] = [next(iter(entry.root.values())) for entry in result.profile.affixes]
    assert item_filter.item_type == [ItemType.Tome]
