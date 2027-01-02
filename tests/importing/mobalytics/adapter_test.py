import json
import typing

import pytest

from src.game_data import GameCatalog
from src.importing import FilenamePart, ImportOptions, ImportRequest
from src.importing.mobalytics import MobalyticsError, fetch_variants_mobalytics, import_mobalytics

if typing.TYPE_CHECKING:
    from collections.abc import Mapping

    from pytest_mock import MockerFixture
    from selenium.webdriver.remote.webelement import WebElement

    from src.type_aliases import JsonObject, JsonValue

URLS = [
    "https://mobalytics.gg/diablo-4/builds/ball-lightning-lurkin?ws-ngf5-1=activeVariantId%2C15",
    "https://mobalytics.gg/diablo-4/builds/rogue-death-trap",
]
BUILD_URL = "https://mobalytics.gg/diablo-4/builds/druid-zaior-pulverize-druid"


def _import(page_source: str, mocker: MockerFixture, *, url: str = BUILD_URL, **options):
    driver = _MobalyticsImportDriver(page_source)
    setup = mocker.patch("src.importing.web.setup_webdriver", return_value=driver)
    options.setdefault("filename_parts", (FilenamePart.SOURCE, FilenamePart.CLASS))
    result = import_mobalytics(ImportRequest(url, ImportOptions(**options)))
    setup.assert_called_once_with(page_load_strategy="eager")
    return result


class _MobalyticsImportDriver:
    current_url = ""
    title = "Mobalytics"

    def __init__(self, page_source: str) -> None:
        self.page_source = page_source

    def get(self, url: str) -> None:
        self.current_url = url

    def find_element(self, *_args, **_kwargs) -> WebElement:
        return typing.cast("WebElement", object())

    def quit(self) -> None:
        return None


def _page_source(state: JsonValue) -> str:
    return f"<html><script>window.__PRELOADED_STATE__={json.dumps(state)};</script></html>"


def _build_state(*variants: JsonObject) -> JsonObject:
    tags = [{"groupSlug": "class", "name": "Druid"}, {"groupSlug": "season", "name": "Season 14"}]
    build = {"name": "Pulverize Druid", "buildVariants": {"values": variants}}
    return {"userGeneratedDocumentBySlug": {"data": {"data": build, "tags": {"data": tags}}}}


def _variant(*slots: JsonObject, variant_id: str = "variant-1", **fields: JsonValue) -> JsonObject:
    return {"id": variant_id, "genericBuilder": {"slots": slots}, **fields}


def _mobalytics_slot(
    slot: str, entity_type: str, title: str, modifiers: Mapping[str, JsonValue] | None = None, icon_url: str = ""
) -> JsonObject:
    return {
        "gameSlotSlug": slot,
        "gameEntity": {"title": title, "type": entity_type, "iconUrl": icon_url, "modifiers": modifiers, "entity": {}},
    }


RING = _mobalytics_slot("ring-1", "items", "Vulpine's Aspect", {"gearStats": [{"id": "willpower"}]})


def test_import_mobalytics_names_unresolved_weapon_filter_by_slot(profile_store, mocker: MockerFixture) -> None:
    mocker.patch("src.importing.mobalytics.filters._get_weapon_type_from_slot_tooltip", return_value=None)
    weapon = _mobalytics_slot(
        "weapon", "uniqueItems", "Sundered Night", {"gearStats": [{"id": "strength"}], "implicitStats": None}
    )
    paragon = {
        "boards": [{"board": {"slug": "barbarian-starting-board"}, "glyph": {"slug": ""}, "rotation": 0}],
        "nodes": [{"slug": "barbarian-starting-board-x11-y14"}],
    }

    result = _import(_page_source(_build_state(_variant(weapon, paragon=paragon))), mocker, export_paragon=True)

    assert result is not None
    assert result.source_name == "mobalytics"
    assert not result.selected_variant
    assert result.profile is profile_store.prepare_new.call_args.kwargs["profile"]
    assert result.paragon is not None
    assert result.paragon.name == "Pulverize Druid"
    assert list(result.profile.affixes[0].root) == ["Weapon"]


def test_import_mobalytics_imports_set_charm_and_deduplicates_identical_rings(
    profile_store, mocker: MockerFixture
) -> None:
    ring_stats = [
        {"id": "willpower"},
        {"id": "critical-strike-chance"},
        {"id": "vulnerable-damage-multiplier"},
        {"id": "critical-strike-damage-multiplier"},
    ]
    slots = [
        _mobalytics_slot("ring-1", "items", "Vulpine's Aspect", {"gearStats": ring_stats, "implicitStats": []}),
        _mobalytics_slot("ring-2", "items", "Archdruid's Aspect", {"gearStats": ring_stats[::-1], "implicitStats": []}),
        _mobalytics_slot(
            "season-12-charm-1",
            "charms",
            "Fer of the Den Mother",
            icon_url="https://cdn.mobalytics.gg/assets/diablo-4/images/charms/might-of-the-den-mother.png",
        ),
    ]

    result = _import(_page_source(_build_state(_variant(*slots))), mocker)

    assert result is not None
    assert result.saved_file_names == ("mobalytics_druid",)
    assert list(result.profile.affixes[0].root) == ["Ring(x2)"]
    assert next(iter(result.profile.charms[0].root.values())).set == ["might_of_the_den_mother"]


def test_import_mobalytics_imports_seal_identity_with_or_without_affixes(profile_store, mocker: MockerFixture) -> None:
    slots = [
        _mobalytics_slot("season-12-seal-1", "seals", "Seal of the Diamond Mind"),
        _mobalytics_slot(
            "season-12-seal-2", "seals", "Seal of the Golden Epiphany", {"sealStats": [{"id": "cooldown-reduction"}]}
        ),
    ]

    result = _import(_page_source(_build_state(_variant(*slots))), mocker)

    assert result is not None
    seals = {seal.unique_aspect[0].name: seal for group in result.profile.seals for seal in group.root.values()}
    assert set(seals) == {"seal_of_the_diamond_mind", "seal_of_the_golden_epiphany"}
    assert seals["seal_of_the_golden_epiphany"].affix_pool[0].count[0].name == "cooldown_reduction"


@pytest.mark.parametrize("suffix", ["", "&other=1", "#1-equipment-8"])
def test_import_mobalytics_selects_the_variant_in_the_url(suffix: str, profile_store, mocker: MockerFixture) -> None:
    state = [
        _build_state(_variant(RING, variant_id="1"), _variant(RING, variant_id="2")),
        {"childrenVariants": [{"id": "1", "title": "Starter"}, {"id": "2", "title": "Endgame"}]},
    ]

    result = _import(_page_source(state), mocker, url=f"{BUILD_URL}?ws-ngf5-1=activeVariantId%2C2{suffix}")

    assert result is not None
    assert result.selected_variant == "Endgame"


def test_import_mobalytics_allows_missing_paragon_and_stale_variant(profile_store, mocker: MockerFixture) -> None:
    url = f"{BUILD_URL}?ws-ngf5-1=activeVariantId%2Cstale-variant"

    result = _import(_page_source(_build_state(_variant(RING))), mocker, url=url)

    assert result is not None
    assert result.paragon is None


def test_import_mobalytics_returns_none_for_archived_build(mocker, caplog) -> None:
    page = _page_source({"userGeneratedDocumentBySlug": {"data": {}}})

    assert _import(f"<p>The page you are looking for is archived</p>{page}", mocker) is None
    assert "Mobalytics build is archived" in caplog.text


@pytest.mark.parametrize(
    ("page_source", "message"),
    [
        ("<script></script>", "No script containing build data was found"),
        (_page_source({"other": []}), "No build data found"),
        (_page_source(_build_state(_variant())), "No variants could be extracted"),
    ],
)
def test_import_mobalytics_reports_unusable_pages(page_source: str, message: str, mocker) -> None:
    with pytest.raises(MobalyticsError, match=message):
        _import(page_source, mocker)


def test_import_mobalytics_rejects_user_profile_builds(mocker, caplog) -> None:
    url = "https://mobalytics.gg/diablo-4/profile/screamheart/builds/15x-thrash-out-of-date"

    assert _import("", mocker, url=url) is None
    assert "Builds from user profiles are not supported" in caplog.text


def test_mobalytics_discovers_and_imports_selected_nested_variant(profile_store, mocker: MockerFixture) -> None:
    state = {
        "cache": [
            _build_state(_variant(RING, variant_id="first"), _variant(RING, variant_id="second")),
            {"childrenVariants": [{"id": "first", "title": "Starter"}, {"id": "second", "title": "Endgame"}]},
        ]
    }
    driver = _MobalyticsImportDriver(_page_source(state))
    mocker.patch("src.importing.web.setup_webdriver", return_value=driver)
    request = ImportRequest(BUILD_URL, ImportOptions(multi_build=True), variant_selection=("second",))

    assert [(variant.id, variant.name) for variant in fetch_variants_mobalytics(request)] == [
        ("first", "Starter"),
        ("second", "Endgame"),
    ]
    result = import_mobalytics(request)
    assert result is not None
    assert result.selected_variant == "Endgame"
    assert result.saved_file_names == ("mobalytics_s14_druid_pulverize_druid_endgame",)


@pytest.mark.parametrize("url", URLS)
def test_import_mobalytics(url: str, mock_ini_loader: MockerFixture, mocker: MockerFixture) -> None:
    GameCatalog()
    mocker.patch("builtins.open", new=mocker.mock_open())
    import_mobalytics(ImportRequest(url, ImportOptions(import_greater_affixes=True, require_greater_affixes=True)))
