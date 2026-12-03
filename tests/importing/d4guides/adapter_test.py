from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from selenium.webdriver.common.options import PageLoadStrategy

from src.game_data import GameCatalog, ItemRarity, ItemType
from src.importing import ImportOptions, ImportRequest, VariantSelection
from src.importing.d4guides import D4GuidesError, D4GuidesImportSource
from src.importing.d4guides.adapter import _browser_talismans, _talisman_ids
from src.importing.d4guides.browser import BrowserTalismanItem, BrowserTalismanSnapshot
from src.profiles import ItemFilterModel, ProfileDocumentStore, ProfileModel
from tests.conftest import D4GUIDES_IMPORT_URLS

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture

    from src.type_aliases import JsonObject

BUILD_URL = "https://d4guides.gg/en/build/necromancer-golem"


def _response(mocker: MockerFixture, *, text: str = "", data: JsonObject | None = None):
    response = mocker.Mock(text=text, status_code=200)
    response.json.return_value = data or {}
    return response


def _mock_source_requests(
    mocker: MockerFixture, payloads: dict[str, JsonObject], build_fixture: str, *, talisman: bool = False
):
    responses = iter(
        [
            _response(mocker, text='<div class="build-editor" data-build-id="build-id"></div>'),
            _response(mocker, data=payloads[build_fixture]),
        ]
    )
    required = mocker.patch("src.importing.d4guides.adapter.get_with_retry", side_effect=responses)
    if talisman:
        talisman_data = payloads["talisman"]
        mocker.patch(
            "src.importing.d4guides.adapter._browser_talismans",
            return_value={
                "endgame": BrowserTalismanSnapshot(
                    seals={
                        "seal-1": BrowserTalismanItem(
                            name="Doombringer", rarity=ItemRarity.Unique, tooltip_lines=("Maximum Life",)
                        )
                    },
                    charms={
                        "charm-unique": BrowserTalismanItem(name="Endurant Faith", rarity=ItemRarity.Unique),
                        "charm-set": BrowserTalismanItem(
                            name="Set Charm", rarity=ItemRarity.Set, set_name="sescherons_fury"
                        ),
                    },
                )
            },
        )

        def catalog_response(url: str, **_kwargs):
            if "items.php" in url:
                return _response(mocker, data=payloads["items"])
            resource = url.rsplit("=", 1)[-1]
            return _response(mocker, data={"success": True, "data": {resource: talisman_data[resource]}})

        required.catalog_get = mocker.patch("src.importing.d4guides.catalog.httpx2.get", side_effect=catalog_response)
    return required


def _mock_store(mocker: MockerFixture):
    store = mocker.Mock()
    store.save_new.side_effect = lambda *, file_name, **_: SimpleNamespace(file_name=file_name)
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=store)
    return store


def _request(
    *,
    multi_build: bool = False,
    selection: tuple[str, ...] | None = None,
    export_paragon: bool = False,
    import_charms: bool = False,
    import_seals: bool = False,
) -> ImportRequest:
    return ImportRequest(
        BUILD_URL,
        options=ImportOptions(
            multi_build=multi_build,
            export_paragon=export_paragon,
            import_charms=import_charms,
            import_seals=import_seals,
            import_greater_affixes=True,
            require_greater_affixes=True,
            custom_file_name="d4guides-test",
        ),
        variant_selection=VariantSelection(selection) if selection is not None else None,
    )


def _filters_by_name(profile: ProfileModel) -> dict[str, ItemFilterModel]:
    return {next(iter(entry.root)): next(iter(entry.root.values())) for entry in profile.affixes}


def test_source_reuses_build_between_variant_discovery_and_import(
    mock_ini_loader, mocker: MockerFixture, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    get_with_retry = _mock_source_requests(mocker, d4guides_payloads, "leveling")
    _mock_store(mocker)
    source = D4GuidesImportSource()
    request = _request()

    variants = source.fetch_variants(request)
    result = source.import_build(request)

    assert [(variant.id, variant.name) for variant in variants] == [("leveling", "Leveling")]
    assert result.source_name == "d4guides"
    assert result.selected_variant == "Leveling"
    assert get_with_retry.call_count == 2
    assert get_with_retry.call_args_list[1].args[0].endswith("/api/v1/builds.php?id=build-id")


def test_import_maps_known_affixes_ga_aspect_and_weapon_and_skips_unknown_data(
    mock_ini_loader, mocker: MockerFixture, caplog, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    _mock_source_requests(mocker, d4guides_payloads, "leveling")
    _mock_store(mocker)

    with caplog.at_level("INFO", logger="src.importing.d4guides.adapter"):
        result = D4GuidesImportSource().import_build(_request())

    filters = _filters_by_name(result.profile)
    helm = filters["Helm"]
    wand = filters["Wand"]
    assert [affix.name for affix in helm.affix_pool[0].count] == ["armor", "intelligence", "maximum_life"]
    assert helm.affix_pool[0].min_count == 3
    assert helm.affix_pool[0].count[0].want_greater is True
    assert helm.min_greater_affix_count == 1
    assert wand.item_type == [ItemType.Wand]
    assert result.profile.aspect_upgrades == ["of_reanimation"]
    assert "Unsupported Seasonal Power" in caplog.text


def test_import_selected_endgame_variant_keeps_uniques_talisman_and_paragon(
    mock_ini_loader, mocker: MockerFixture, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    requests = _mock_source_requests(mocker, d4guides_payloads, "endgame", talisman=True)
    store = _mock_store(mocker)

    result = D4GuidesImportSource().import_build(
        _request(multi_build=True, selection=("endgame",), export_paragon=True, import_charms=True, import_seals=True)
    )

    filters = list(_filters_by_name(result.profile).values())
    unique_names = {item.unique_aspect[0].name for item in filters if item.unique_aspect}
    charms = [charm for group in result.profile.charms for charm in group.root.values()]
    seals = [seal for group in result.profile.seals for seal in group.root.values()]
    assert result.selected_variant == "Endgame"
    assert result.saved_file_names == ("d4guides-test",)
    assert store.save_new.call_count == 1
    assert unique_names == {"ring_of_mendeln", "mace_of_king_leoric", "lidless_wall"}
    assert {item.item_type[0] for item in filters if item.unique_aspect} == {
        ItemType.Ring,
        ItemType.Mace,
        ItemType.Shield,
    }
    assert {charm.unique_aspect[0].name for charm in charms if charm.unique_aspect} == {"endurant_faith"}
    assert {charm.set[0] for charm in charms if charm.set} == {"sescherons_fury"}
    assert seals[0].unique_aspect[0].name == "doombringer"
    assert seals[0].rarities == [ItemRarity.Unique]
    assert all("resource=all" not in call.args[0] for call in requests.catalog_get.call_args_list)
    assert result.paragon is not None
    assert [board.name for board in result.paragon.paragon_boards_list[0]] == [
        "necromancer-starting-board",
        "necromancer-cult-leader",
    ]


def test_import_unknown_unique_keeps_supported_affixes_without_new_unique(
    mock_ini_loader, mocker: MockerFixture, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    _mock_source_requests(mocker, d4guides_payloads, "endgame")
    _mock_store(mocker)

    result = D4GuidesImportSource().import_build(_request(multi_build=True, selection=("midgame",)))

    item = next(iter(_filters_by_name(result.profile).values()))
    assert item.unique_aspect == []
    assert item.item_type == [ItemType.Helm]
    assert item.rarities == [ItemRarity.Unique]
    assert item.affix_pool[0].count[0].name == "armor"


def test_import_without_talisman_options_does_not_fetch_catalog(
    mock_ini_loader, mocker: MockerFixture, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    get_with_retry = _mock_source_requests(mocker, d4guides_payloads, "leveling")
    _mock_store(mocker)

    D4GuidesImportSource().import_build(_request(import_charms=False, import_seals=False))

    assert get_with_retry.call_count == 2


def test_talisman_ids_ignore_empty_charm_slots() -> None:
    raw = cast("JsonObject", {"talisman_setup": {"seal_id": 9, "charms": [156, 157, 155, None, None, None]}})

    assert _talisman_ids(raw, _request(import_charms=True, import_seals=True)) == ("9", ["156", "157", "155"])


def test_import_continues_when_talisman_catalog_is_unavailable(
    mock_ini_loader, mocker: MockerFixture, caplog, d4guides_payloads: dict[str, JsonObject]
) -> None:
    GameCatalog()
    _mock_source_requests(mocker, d4guides_payloads, "endgame")
    mocker.patch("src.importing.d4guides.adapter._browser_talismans", return_value={})
    mocker.patch("src.importing.d4guides.catalog.httpx2.get", return_value=mocker.Mock(status_code=404))
    _mock_store(mocker)

    with caplog.at_level("WARNING", logger="src.importing.d4guides.catalog"):
        result = D4GuidesImportSource().import_build(
            _request(multi_build=True, selection=("endgame",), import_charms=True, import_seals=True)
        )

    assert result.profile.affixes
    unique_types = {item.item_type[0] for item in _filters_by_name(result.profile).values() if item.unique_aspect}
    assert unique_types == {ItemType.Ring, ItemType.Mace, ItemType.Shield}
    charm = next(iter(result.profile.charms[0].root.values()))
    assert charm.affix_pool[0].count[0].name == "all_stats"
    seal = next(iter(result.profile.seals[0].root.values()))
    assert seal.affix_pool[0].count[0].name == "maximum_life"
    assert "D4Guides seals catalog" in caplog.text
    assert "D4Guides charms catalog" in caplog.text
    assert "D4Guides sets catalog" in caplog.text


def test_browser_talisman_does_not_wait_for_full_page_loading(mocker: MockerFixture) -> None:
    driver = mocker.Mock()
    setup = mocker.patch("src.importing.d4guides.adapter.setup_webdriver", return_value=driver)
    extract = mocker.patch(
        "src.importing.d4guides.adapter.extract_talisman_snapshot", return_value=BrowserTalismanSnapshot()
    )
    variant = cast(
        "JsonObject",
        {
            "id": "leveling",
            "slug": "leveling",
            "talisman_setup": {"seal_id": 9, "charms": [156, 157, 155, None, None, None]},
        },
    )

    result = _browser_talismans(BUILD_URL, [variant], _request(import_charms=True, import_seals=True))

    setup.assert_called_once_with(PageLoadStrategy.none)
    extract.assert_called_once_with(driver, f"{BUILD_URL}?v=leveling", "9", ["156", "157", "155"])
    driver.quit.assert_called_once_with()
    assert result == {"leveling": BrowserTalismanSnapshot()}


@pytest.mark.parametrize(
    ("url", "page", "build", "message"),
    [
        ("https://example.invalid/build", "", {}, "Invalid D4Guides URL"),
        (BUILD_URL, "<html></html>", {}, "No build ID found"),
        (BUILD_URL, 'data-build-id="missing"', {"success": True, "data": {}}, "No build data returned"),
    ],
)
def test_source_reports_invalid_source_data(url, page, build, message, mocker: MockerFixture) -> None:
    responses = [_response(mocker, text=page)]
    if build:
        responses.append(_response(mocker, data=build))
    mocker.patch("src.importing.d4guides.adapter.get_with_retry", side_effect=responses)

    with pytest.raises(D4GuidesError, match=message):
        D4GuidesImportSource().fetch_variants(ImportRequest(url))


@pytest.mark.parametrize("url", D4GUIDES_IMPORT_URLS)
def test_import_d4guides_live(url: str, mock_ini_loader, mocker: MockerFixture, tmp_path: Path) -> None:
    mocker.patch.object(ProfileDocumentStore, "default", return_value=ProfileDocumentStore(tmp_path, full_dump=False))
    source = D4GuidesImportSource()
    request = ImportRequest(url, options=ImportOptions(import_charms=True, import_seals=True))

    variants = source.fetch_variants(request)
    result = source.import_build(request)

    assert variants
    assert result.source_name == "d4guides"
    assert result.saved_file_names
