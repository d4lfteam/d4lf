from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

import src.item.filter.engine as engine_module
from src.game_data import ItemRarity, ItemType
from src.item import Item
from src.item.filter.engine import FilterEngine
from src.profiles import ParagonPayloadModel, ProfileDocumentStore, ProfileModel
from src.settings import GeneralModel

if TYPE_CHECKING:
    from src.item.filter import ProfileLoadReport

UPGRADES = "AspectUpgrades: [accelerating]\n"


@pytest.fixture
def settings(tmp_path, mocker) -> SimpleNamespace:
    (tmp_path / "profiles").mkdir()
    settings = SimpleNamespace(general=GeneralModel(), user_dir=tmp_path, save_value=mocker.Mock())
    mocker.patch.object(engine_module, "get_settings", return_value=settings)
    return settings


def _write(settings: SimpleNamespace, **profiles: str) -> None:
    settings.general.profiles = list(profiles)
    for name, text in profiles.items():
        _path(settings, name).write_text(text, encoding="utf-8")


def _path(settings: SimpleNamespace, name: str):
    return settings.user_dir / "profiles" / f"{name}.yaml"


def _reports(engine: FilterEngine) -> list[ProfileLoadReport]:
    reports: list[ProfileLoadReport] = []
    engine.register_profile_failure_listener(reports.append)
    return reports


def test_paragon_payloads_are_keyed_by_file_name(settings) -> None:
    board = {"Name": "Starting Board", "Glyph": "glyph_name", "Rotation": 0, "Nodes": [False] * 441}
    profile = ProfileModel(name="any", Paragon={"Name": "Build Name", "ParagonBoardsList": [[board]]})
    store = ProfileDocumentStore(settings.user_dir / "profiles", full_dump=False)
    document = store.prepare_new(file_name="typed_paragon", profile=profile)
    store.save_new(document, source="https://example.invalid")
    settings.general.profiles = ["typed_paragon"]

    assert isinstance(FilterEngine().get_paragon_filters()["typed_paragon"], ParagonPayloadModel)


def test_invalid_profile_is_reported_and_valid_profiles_are_kept(settings) -> None:
    _write(settings, good=UPGRADES, bad="[invalid")
    engine = FilterEngine()
    reports = _reports(engine)
    engine.load_files()

    assert engine.rules.aspect_upgrade_filters == {"good": ["accelerating"]}
    assert [(report.skipped, report.message) for report in reports] == [(("bad",), "Skipped enabled profiles: bad.")]


def test_profile_is_removed_from_settings_only_after_second_missing_check(settings) -> None:
    _write(settings, good=UPGRADES)
    settings.general.profiles = ["good", "missing"]
    engine = FilterEngine()
    engine.load_files()
    settings.save_value.assert_not_called()

    assert engine.did_files_change()
    engine.load_files()

    settings.save_value.assert_called_once_with("general", "profiles", "good")
    settings.general.profiles = ["good"]
    assert not engine.did_files_change()


def test_invalid_profile_edit_emits_one_report_per_file_version(settings) -> None:
    _write(settings, bad="[invalid")
    engine = FilterEngine()
    reports = _reports(engine)
    engine.load_files()
    engine.load_files()
    _path(settings, "bad").write_text("[still-invalid", encoding="utf-8")
    engine.load_files()

    message = "Skipped enabled profiles: bad. Filtering is running without profile rules."
    assert [report.message for report in reports] == [message, message]


def test_disabled_category_still_loads_and_reports_invalid_profiles(settings) -> None:
    _write(settings, invalid="[invalid")
    settings.general.filter_equipment = False
    engine = FilterEngine()
    reports = _reports(engine)

    assert engine.should_keep(Item(item_type=ItemType.Helm, power=900, rarity=ItemRarity.Rare)).skipped
    assert [report.skipped for report in reports] == [("invalid",)]


def test_reload_revalidates_only_changed_profiles(settings, mocker) -> None:
    _write(settings, first="AspectUpgrades: []", second="AspectUpgrades: []")
    load = mocker.spy(ProfileDocumentStore, "load")
    engine = FilterEngine()
    engine.load_files()
    assert not engine.did_files_change()

    _path(settings, "first").write_text(UPGRADES, encoding="utf-8")
    assert engine.did_files_change()
    engine.load_files()

    assert load.call_count == 3
    assert engine.rules.aspect_upgrade_filters == {"first": ["accelerating"]}


def test_profile_list_change_reloads_rules(settings) -> None:
    _write(settings, first=UPGRADES, second=UPGRADES)
    settings.general.profiles = ["first"]
    engine = FilterEngine()
    assert list(engine.for_scan().rules.aspect_upgrade_filters) == ["first"]
    settings.general.profiles = ["second"]
    assert list(engine.for_scan().rules.aspect_upgrade_filters) == ["second"]


def test_settings_apply_to_the_next_item_but_not_to_a_running_scan(settings) -> None:
    mythic = Item(item_type=ItemType.Helm, power=900, rarity=ItemRarity.Mythic)
    engine = FilterEngine()
    scan = engine.for_scan()
    assert engine.should_keep(mythic).keep

    settings.general.filter_equipment = False

    assert engine.should_keep(mythic).skipped
    assert scan.should_keep(mythic).keep
