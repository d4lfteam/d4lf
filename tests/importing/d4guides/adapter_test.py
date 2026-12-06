import logging
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing import ImportOptions, ImportRequest, VariantSelection
from src.importing.d4guides import D4GuidesError, D4GuidesImportSource
from src.profiles import ItemFilterModel, ProfileDocumentStore, ProfileModel
from tests.conftest import D4GUIDES_IMPORT_URLS

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture

    from src.type_aliases import JsonObject

BUILD_URL = "https://d4guides.gg/en/build/necromancer-golem"


def _mock_requests(mocker: MockerFixture, build: JsonObject, page: str = '<div data-build-id="build-id"></div>'):
    responses = [mocker.Mock(text=page), mocker.Mock(json=mocker.Mock(return_value=build))]
    return mocker.patch("src.importing.d4guides.adapter.get_with_retry", side_effect=responses)


def _mock_store(mocker: MockerFixture):
    store = mocker.Mock()
    store.save_new.side_effect = lambda *, file_name, **_: SimpleNamespace(file_name=file_name)
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=store)
    return store


def _request(
    url: str = BUILD_URL,
    *,
    selection: tuple[str, ...] | None = None,
    talismans: bool = False,
    export_paragon: bool = False,
) -> ImportRequest:
    return ImportRequest(
        url,
        options=ImportOptions(
            import_charms=talismans,
            import_seals=talismans,
            export_paragon=export_paragon,
            multi_build=selection is not None,
            import_greater_affixes=True,
            require_greater_affixes=True,
            custom_file_name="d4guides-test",
        ),
        variant_selection=VariantSelection(selection) if selection is not None else None,
    )


def _filters(profile: ProfileModel) -> dict[str, ItemFilterModel]:
    return {name: item_filter for entry in profile.affixes for name, item_filter in entry.root.items()}


def test_source_reuses_build_between_variant_discovery_and_import(mock_ini_loader, mocker, d4guides_build) -> None:
    requests = _mock_requests(mocker, d4guides_build)
    _mock_store(mocker)
    source = D4GuidesImportSource()

    variants = source.fetch_variants(_request())
    result = source.import_build(_request())

    assert [(variant.id, variant.name) for variant in variants] == [("1", "Midgame"), ("2", "Endgame")]
    assert result.selected_variant == "Midgame"
    assert requests.call_args_list[1].args[0] == "https://d4guides.gg/api/v1/builds.php?id=build-id"
    assert requests.call_count == 2


def test_import_maps_affixes_primary_core_stat_and_aspect(mock_ini_loader, mocker, d4guides_build) -> None:
    GameCatalog()
    _mock_requests(mocker, d4guides_build)
    _mock_store(mocker)

    result = D4GuidesImportSource().import_build(_request())

    chest = _filters(result.profile)["ChestArmor"]
    assert [(affix.name, affix.want_greater) for affix in chest.affix_pool[0].count] == [
        ("maximum_life", True),
        ("intelligence", False),
        ("armor", False),
    ]
    assert chest.affix_pool[0].min_count == 3
    assert chest.min_greater_affix_count == 1
    assert result.profile.aspect_upgrades == ["of_disobedience"]


def test_import_url_variant_maps_uniques_weapons_and_offhand(mock_ini_loader, mocker, d4guides_build) -> None:
    GameCatalog()
    _mock_requests(mocker, d4guides_build)
    _mock_store(mocker)

    result = D4GuidesImportSource().import_build(_request(f"{BUILD_URL}?v=endgame"))

    filters = _filters(result.profile)
    assert result.selected_variant == "Endgame"
    assert set(filters) == {"Focus", "Weapon"}
    assert filters["Weapon"].item_type == WEAPON_TYPES
    assert filters["Focus"].item_type == [ItemType.Focus, ItemType.Shield]
    assert filters["Focus"].unique_aspect[0].name == "lidless_wall"
    assert filters["Focus"].affix_pool[0].min_count == 1


def test_import_selected_variants_with_talismans_and_paragon(
    mock_ini_loader, mocker, d4guides_build, talisman_catalog
) -> None:
    GameCatalog()
    _mock_requests(mocker, d4guides_build)
    store = _mock_store(mocker)
    load_catalog = mocker.patch("src.importing.d4guides.adapter.load_talisman_catalog", return_value=talisman_catalog)

    result = D4GuidesImportSource().import_build(_request(selection=("2",), export_paragon=True, talismans=True))

    load_catalog.assert_called_once_with(BUILD_URL)
    assert store.save_new.call_count == 1
    assert result.selected_variant == "Endgame"
    assert [seal.unique_aspect[0].name for group in result.profile.seals for seal in group.root.values()] == [
        "seal_of_the_diamond_mind"
    ]
    assert [charm.unique_aspect[0].name for group in result.profile.charms for charm in group.root.values()] == [
        "bloodless_scream"
    ]
    assert result.paragon is not None
    assert result.paragon.paragon_boards_list[0][0].name == "necromancer-starting-board"


def test_import_without_talisman_options_skips_browser(mock_ini_loader, mocker, d4guides_build) -> None:
    _mock_requests(mocker, d4guides_build)
    _mock_store(mocker)
    load_catalog = mocker.patch("src.importing.d4guides.adapter.load_talisman_catalog")

    D4GuidesImportSource().import_build(_request())

    load_catalog.assert_not_called()


def test_source_reports_missing_build_id(mocker) -> None:
    _mock_requests(mocker, {}, page="<html></html>")

    with pytest.raises(D4GuidesError, match="No build ID found"):
        D4GuidesImportSource().fetch_variants(ImportRequest(BUILD_URL))


@pytest.mark.flaky(reruns=2, reruns_delay=30, only_rerun=[ConnectionError])
@pytest.mark.parametrize("url", D4GUIDES_IMPORT_URLS)
def test_import_d4guides_live(url: str, mock_ini_loader, mocker: MockerFixture, tmp_path: Path, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="src.importing.web")
    mocker.patch.object(ProfileDocumentStore, "default", return_value=ProfileDocumentStore(tmp_path, full_dump=False))
    source = D4GuidesImportSource()
    request = ImportRequest(url, options=ImportOptions(import_charms=True, import_seals=True))

    variants = source.fetch_variants(request)
    result = source.import_build(request)

    assert variants
    assert result.saved_file_names
    assert result.profile.affixes
    assert result.profile.charms
    assert result.profile.seals
