from typing import TYPE_CHECKING

import pytest

from src.importing import ImportOptions, ImportRequest
from src.importing.maxroll import fetch_variants_maxroll, import_maxroll
from src.importing.maxroll.planner import PlannerBuild
from src.profiles import ProfileDocumentStore

from .items_test import game_data

if TYPE_CHECKING:
    from pathlib import Path

    from src.importing import ImportResult
    from src.importing.maxroll.models import GameItem, PlannerItem, PlannerProfile

URL = "https://maxroll.gg/d4/planner/test-profile"
URLS = [
    "https://maxroll.gg/d4/build-guides/auradin-guide",
    "https://maxroll.gg/d4/build-guides/ball-lightning-sorcerer-guide",
    "https://maxroll.gg/d4/build-guides/blessed-hammer-paladin-guide",
    "https://maxroll.gg/d4/build-guides/double-swing-barbarian-guide",
    "https://maxroll.gg/d4/build-guides/frozen-orb-sorcerer-guide",
    "https://maxroll.gg/d4/build-guides/minion-necromancer-guide",
    "https://maxroll.gg/d4/build-guides/quill-volley-spiritborn-guide",
    "https://maxroll.gg/d4/build-guides/shield-of-retribution-paladin-guide",
    "https://maxroll.gg/d4/build-guides/whirlwind-barbarian-guide",
    "https://maxroll.gg/d4/planner/n42m2s0u#3",
]
GAME_ITEMS: dict[str, GameItem] = {
    "mythic-helm": {"type": "Helm", "magicType": 4, "name": "Harlequin Crest"},
    "new-unique-ring": {"type": "Ring", "magicType": 2, "name": "Unreleased Ring"},
    "legendary-gloves": {"type": "Gloves", "magicType": 1, "name": "Gloves"},
    "nameless-boots": {"type": "Boots"},
    "unique-charm": {"type": "Charm", "magicType": 4, "name": "Hellfire Torch"},
    "set-charm": {"type": "Charm", "magicType": 3, "name": "Set Charm", "set": "set"},
    "seal": {"type": "HoradricSeal", "name": "Seal"},
}


@pytest.fixture
def planner(mock_ini_loader, mocker, caplog):
    caplog.set_level("WARNING", logger="src.importing")
    data = game_data(
        {
            "dexterity": {"id": 1, "attributes": [{"id": 20}]},
            "aspect": {"id": 2, "prefix": "Accelerating"},
            "new-aspect": {"id": 3, "suffix": "of the Unreleased"},
        }
    ) | {"items": GAME_ITEMS, "itemSets": {"set": {"name": "Sescheron's Fury"}}}
    mocker.patch("src.importing.maxroll.adapter.load_game_data", return_value=data)
    return mocker.patch("src.importing.maxroll.adapter.load_planner")


def _build(*profiles: PlannerProfile, items: list[PlannerItem] | None = None) -> PlannerBuild:
    return PlannerBuild(
        name="Build",
        class_name="Barbarian",
        season="14",
        profiles=list(profiles),
        items={str(index): item for index, item in enumerate(items or [])},
        profile_index=0,
    )


def _import(options: ImportOptions | None = None, selection: tuple[str, ...] | None = None) -> ImportResult:
    result = import_maxroll(ImportRequest(URL, options=options or ImportOptions(), variant_selection=selection))
    assert result is not None
    return result


@pytest.mark.parametrize("url", URLS)
def test_import_maxroll(url: str, mock_ini_loader, mocker, tmp_path: Path) -> None:
    mocker.patch.object(ProfileDocumentStore, "default", return_value=ProfileDocumentStore(tmp_path, full_dump=False))

    assert import_maxroll(
        ImportRequest(url, options=ImportOptions(import_greater_affixes=True, require_greater_affixes=True))
    )


def test_foreign_urls_are_rejected(planner) -> None:
    request = ImportRequest("https://example.invalid/build")

    assert import_maxroll(request) is None
    assert fetch_variants_maxroll(request) == []
    planner.assert_not_called()


def test_unreachable_sites_are_reported(planner, mocker, caplog) -> None:
    planner.side_effect = ConnectionError
    assert import_maxroll(ImportRequest(URL)) is None
    assert fetch_variants_maxroll(ImportRequest(URL)) == []
    planner.side_effect = None
    mocker.patch("src.importing.maxroll.adapter.load_game_data", side_effect=ConnectionError)
    assert import_maxroll(ImportRequest(URL)) is None

    assert caplog.messages == ["Couldn't get planner", "Couldn't get planner", "Couldn't get planner data"]


def test_variants_exclude_hidden_profiles_and_keep_their_position(planner) -> None:
    planner.return_value = _build({"hidden": True}, {"name": "Visible"}, {})

    variants = fetch_variants_maxroll(ImportRequest(URL))

    assert [(variant.id, variant.name) for variant in variants] == [("1", "Visible"), ("2", "Profile 3")]


@pytest.mark.parametrize(
    ("multi_build", "selection", "expected"),
    [
        (False, None, ("maxroll_s14_barbarian_build_default",)),
        (True, ("1",), ("maxroll_s14_barbarian_build_pit_push",)),
        (True, None, ("maxroll_s14_barbarian_build_default", "maxroll_s14_barbarian_build_pit_push")),
    ],
)
def test_import_extracts_the_selected_profiles(planner, profile_store, multi_build, selection, expected) -> None:
    planner.return_value = _build(
        {"name": "Default", "items": {"4": 0}},
        {"name": "Pit Push", "items": {"4": 0}},
        items=[{"id": "mythic-helm", "explicits": []}],
    )

    result = _import(ImportOptions(multi_build=multi_build), selection)

    assert result.source_name == "maxroll"
    assert result.saved_file_names == expected


def test_import_maps_equipment(planner, profile_store, caplog) -> None:
    planner.return_value = _build(
        {"items": {str(slot): slot for slot in range(7)}},
        items=[
            {"id": "mythic-helm", "explicits": []},
            {"id": "new-unique-ring", "explicits": [{"nid": 1}]},
            {"id": "legendary-gloves", "explicits": [{"nid": 1}], "aspects": [{"nid": 2}]},
            {"id": "legendary-gloves", "explicits": [], "aspects": [{"nid": 3}]},
            {"id": "legendary-gloves", "aspects": []},
            {"id": "nameless-boots"},
            {"id": "missing"},
        ],
    )

    profile = _import().profile

    filters = {name: item_filter for entry in profile.affixes for name, item_filter in entry.root.items()}
    assert filters.keys() == {"Helm", "Ring", "Gloves"}
    assert filters["Helm"].unique_aspect[0].name == "harlequin_crest"
    assert filters["Helm"].affix_pool == []
    assert filters["Ring"].unique_aspect == []
    assert [affix.name for affix in filters["Ring"].affix_pool[0].count] == ["dexterity"]
    assert profile.aspect_upgrades == ["accelerating"]
    assert caplog.messages == [
        "Unknown unique aspect Unreleased Ring, please report a bug.",
        "Found legendary aspect 'of_the_unreleased' that is not in our aspect data, unable to add to AspectUpgrades. Please report a bug.",
        "Skipping Gloves because it had no supported affixes or unique aspect.",
        "Skipping Gloves because it had no supported affixes or unique aspect.",
        "Couldn't determine item name for nameless-boots from data provided by Maxroll. Skipping item.",
        "Couldn't find item type for missing from mapping data provided by Maxroll. Skipping item.",
    ]


def test_import_maps_charms_and_seals(planner, profile_store, caplog) -> None:
    planner.return_value = _build(
        {"items": {str(slot): slot for slot in range(5)}},
        items=[
            {"id": "unique-charm", "explicits": []},
            {"id": "set-charm", "explicits": []},
            {"id": "seal", "explicits": [{"nid": 1}]},
            {"id": "seal", "explicits": []},
            {"id": "set-charm"},
        ],
    )

    profile = _import().profile

    charms = [charm for entry in profile.charms for charm in entry.root.values()]
    assert [aspect.name for charm in charms for aspect in charm.unique_aspect] == ["hellfire_torch"]
    assert [name for charm in charms for name in charm.set] == ["sescherons_fury"]
    assert len(profile.seals) == 1
    assert caplog.messages == [
        "Skipping Seal because it had no supported affixes, unique aspect, or set name.",
        "Maxroll is providing unreliable data for Seals/Charms, skipping a charm for this build.",
    ]
