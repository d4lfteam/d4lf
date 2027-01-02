import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from src.importing import ImportOptions, ImportRequest
from src.importing.d2core import D2CoreImportError, D2CoreImportSource
from src.importing.d2core.browser import BrowserSnapshot
from src.importing.d2core.errors import NO_USABLE_VARIANT, SCHEMA_DRIFT
from src.importing.d2core.planner import PlannerBuild

if TYPE_CHECKING:
    from src.importing import ImportResult
    from src.type_aliases import JsonObject, JsonValue

DATA = Path(__file__).parent / "data"
RARE_HELM: JsonObject = {"0": {"type": "rare", "itemType": "Helm", "mods": [{"name": "all_stats"}]}}


class Planner:
    def __init__(self, build: JsonObject) -> None:
        self.catalogs: JsonObject = json.loads((DATA / "catalogs.json").read_text())
        self.fetched: list[str] = []
        self.source = D2CoreImportSource(
            snapshot=BrowserSnapshot(PlannerBuild.model_validate(build), "fixture"), catalog_fetcher=self.fetch
        )

    def fetch(self, url: str) -> JsonValue:
        kind = url.rsplit("/", 1)[-1].split("_", 1)[0]
        self.fetched.append(kind)
        return self.catalogs[kind]

    def run(
        self, *, variant: str = "", selection: tuple[str, ...] | None = None, options: ImportOptions | None = None
    ) -> ImportResult:
        url = f"https://d2core.com/d4/planner?bd=offline{variant}"
        request = ImportRequest(url, options=options or ImportOptions(), variant_selection=selection)
        return self.source.import_build(request)


def _fixture(name: str) -> Planner:
    return Planner(json.loads((DATA / name).read_text()))


def _build(*variants: JsonValue, **metadata: JsonValue) -> Planner:
    return Planner({"char": "Druid", "variants": variants} | metadata)


def test_source_discovers_variants_and_imports_the_selection_once(profile_store) -> None:
    planner = _build(
        {"name": "Duplicate", "gear": RARE_HELM}, {"name": "Duplicate", "gear": RARE_HELM}, {"gear": RARE_HELM}
    )

    variants = planner.source.fetch_variants(ImportRequest("https://www.d2core.com/d4/planner?bd=offline&lang=zhCN"))
    result = planner.run(selection=("3", "1"), options=ImportOptions(multi_build=True, custom_file_name="offline"))

    assert [(item.id, item.name) for item in variants] == [("1", "Duplicate"), ("2", "Duplicate"), ("3", "Variant 3")]
    assert result.source_name == "d2core"
    assert result.selected_variant == "Duplicate"
    assert result.saved_file_names == ("offline_1", "offline_2")
    assert profile_store.save_new.call_args.kwargs["source"] == "https://www.d2core.com/d4/planner?bd=offline&lang=enUS"
    assert planner.fetched == ["affix"]


def test_source_acquires_the_snapshot_once(mocker, profile_store) -> None:
    acquire = mocker.patch("src.importing.d2core.source.acquire_snapshot")
    planner = _build({"gear": RARE_HELM})
    acquire.return_value = planner.source._snapshot
    planner.source._snapshot = None

    planner.source.fetch_variants(ImportRequest("https://d2core.com/d4/planner?bd=offline"))
    planner.run()

    acquire.assert_called_once()


@pytest.mark.parametrize(("variant", "expected"), [("&var=2", "Second"), ("&var=9", "First"), ("&var=0", "First")])
def test_single_import_uses_the_url_variant_or_the_first(profile_store, variant: str, expected: str) -> None:
    planner = _build({"name": "First", "gear": RARE_HELM}, {"name": "Second", "gear": RARE_HELM})

    assert planner.run(variant=variant).selected_variant == expected


@pytest.mark.parametrize(("char", "expected"), [("Paladin", "paladin"), ("Newclass", "unknown"), (None, "unknown")])
def test_file_name_uses_build_metadata(profile_store, char: str | None, expected: str) -> None:
    planner = _build({"name": "Default", "gear": RARE_HELM}, char=char, title="Title", season=14)

    assert planner.run().saved_file_name == f"d2core_s14_{expected}_title_default"


def test_failed_optional_catalog_only_affects_variants_that_need_it(profile_store, caplog) -> None:
    planner = _build(
        {"name": "Equipment", "gear": RARE_HELM},
        {"name": "Optional", "gear": RARE_HELM, "charms": [{"type": "Charm", "key": "missing"}]},
    )
    planner.catalogs["talisman"] = {"unexpected": []}
    caplog.set_level("INFO", logger="src.importing.d2core")

    planner.run(options=ImportOptions(multi_build=True))

    assert planner.fetched == ["affix", "talisman"]
    assert caplog.messages == [
        "D2C-W121 d2core import degraded (Optional talisman)",
        "d2core import complete: created_profiles=2 warnings=1",
    ]


def test_unsupported_entries_do_not_load_optional_catalogs(profile_store, caplog) -> None:
    helm: JsonObject = {"type": "legendary", "key": "x", "itemType": "Helm", "transfiguredAspect": "crafted"}
    planner = _build({"gear": {"0": helm}, "charms": [{"type": "skill", "key": "not-a-talisman"}]})

    planner.run()

    assert planner.fetched == ["affix"]
    assert "D2C-W12" not in caplog.text


def test_optional_modules_without_output_are_reported(profile_store, caplog) -> None:
    helm: JsonObject = {"type": "legendary", "key": "missing", "itemType": "Helm"}
    planner = _build(
        {
            "name": "Default",
            "gear": {"0": helm},
            "charms": [{"type": "Charm", "key": "missing"}, {"type": "HoradricSeal", "key": "missing"}],
            "paragon": {"missing": {}},
        },
        char="Newclass",
    )

    planner.run(options=ImportOptions(export_paragon=True))

    assert [message for message in caplog.messages if "D2C-W122" in message] == [
        f"D2C-W122 d2core import degraded (Default {module})" for module in ("aspect", "charm", "seal", "paragon")
    ]


def test_warnings_deduplicate_within_a_variant(profile_store, caplog) -> None:
    caplog.set_level("WARNING", logger="src.importing")
    gear: JsonObject = {"0": {"itemType": "Helm", "mods": [{"name": "unknown"}, {"name": "unknown"}]}}
    planner = _build({"name": "Duplicate", "gear": gear}, {"name": "Duplicate", "gear": gear})

    planner.run(options=ImportOptions(multi_build=True))

    assert caplog.messages == ["D2C-W110 d2core import degraded (Duplicate equipment unknown)"] * 2


@pytest.mark.parametrize("variants", [[], [{"name": "Narrative", "gear": {}}]])
def test_import_without_usable_equipment_fails(profile_store, caplog, variants) -> None:
    with pytest.raises(D2CoreImportError) as error:
        _build(*variants).run()

    assert error.value.code == NO_USABLE_VARIANT
    assert caplog.messages[-1] == "D2C-E150 None of the selected d2core Variants had usable equipment"
    profile_store.save_new.assert_not_called()


def test_closing_the_session_stops_a_running_import_from_saving(mocker, profile_store) -> None:
    planner = _build({"gear": RARE_HELM})
    fetch = planner.fetch

    def close_during_fetch(url: str) -> JsonValue:
        planner.source.close()
        return fetch(url)

    mocker.patch.object(planner.source, "_fetch_catalog", close_during_fetch)

    with pytest.raises(D2CoreImportError, match="session is closed") as error:
        planner.run()

    assert error.value.code == SCHEMA_DRIFT
    assert planner.fetched == ["affix"]
    profile_store.save_new.assert_not_called()


def test_closing_while_the_browser_loads_skips_the_catalogs(mocker) -> None:
    catalog_fetcher = mocker.Mock()
    source = D2CoreImportSource(catalog_fetcher=catalog_fetcher)
    mocker.patch("src.importing.d2core.source.acquire_snapshot", side_effect=lambda _: source.close())

    with pytest.raises(D2CoreImportError, match="session is closed"):
        source.import_build(ImportRequest("https://www.d2core.com/d4/planner?bd=offline"))

    catalog_fetcher.assert_not_called()


def test_closed_session_rejects_requests_without_opening_a_browser(mocker) -> None:
    acquire = mocker.patch("src.importing.d2core.source.acquire_snapshot")
    source = D2CoreImportSource()
    source.close()
    request = ImportRequest("https://d2core.com/d4/planner?bd=offline")

    with pytest.raises(D2CoreImportError, match="session is closed"):
        source.fetch_variants(request)
    with pytest.raises(D2CoreImportError, match="session is closed"):
        source.import_build(request)

    acquire.assert_not_called()


def test_import_skips_variants_without_equipment(profile_store, caplog) -> None:
    result = _fixture("planner_2216.json").run(options=ImportOptions(multi_build=True, export_paragon=True))

    assert len(result.saved_file_names) == 3
    assert sum("D2C-W102" in message for message in caplog.messages) == 2


def test_import_covers_every_supported_module(profile_store) -> None:
    result = _fixture("planner_1ZsP.json").run(
        options=ImportOptions(
            multi_build=True, custom_file_name="matrix", import_greater_affixes=True, export_paragon=True
        )
    )

    assert len(result.saved_file_names) == 9
    profiles = {call.kwargs["file_name"]: call.kwargs["profile"] for call in profile_store.prepare_new.call_args_list}
    assert profiles["matrix_2"].aspect_upgrades == ["accelerating"]
    assert profiles["matrix_3"].affixes[0].root["Helm"].unique_aspect[0].name == "100000_steps"
    assert profiles["matrix_4"].charms[0].root["Charm"].affix_pool[0].count[0].name == "all_stats"
    assert profiles["matrix_4"].charms[0].root["Charm"].set == ["survival"]
    assert profiles["matrix_5"].seals[0].root["HoradricSeal"].affix_pool[0].count[0].name == (
        "adept_action_damage_reduction_while_moving"
    )
    assert profiles["matrix_6"].affixes[0].root["Helm"].affix_pool[0].count[0].want_greater
    assert profiles["matrix_7"].paragon.paragon_boards_list[0][0].board_id == "fixture-board"
