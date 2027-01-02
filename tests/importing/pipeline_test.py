import pytest

from src.game_data import ItemType
from src.importing import FilenamePart, ImportOptions, ImportRequest, ImportSourceError
from src.importing.pipeline import ExtractedBuild, Variant, save_build
from src.profiles import CharmFilterModel, ItemFilterModel, ProfileDocumentStore, SealFilterModel

URL = "https://example.invalid/build"


def _variant(name: str = "Pit Push", *item_types: ItemType) -> Variant:
    filters = [ItemFilterModel(item_type=[item_type], min_power=100) for item_type in item_types or (ItemType.Ring,)]
    return Variant(name=name, affix_filters=filters)


def _save(*variants: Variant, **options):
    build = ExtractedBuild("maxroll", "Spiritborn", "Touch of Death", "12", list(variants))
    return save_build(build, ImportRequest(url=URL, options=ImportOptions(**options)), URL)


def test_run_saves_single_variant_and_attaches_paragon(profile_store, mocker) -> None:
    add_to_profiles = mocker.patch("src.importing.pipeline.add_to_profiles")
    variant = _variant()
    variant.aspect_upgrade_filters = ["accelerating"]
    variant.paragon_steps = [
        [{"Name": "spiritborn-starting-board", "Glyph": "", "Rotation": "0°", "Nodes": [False] * 441}]
    ]
    variant.paragon_build_name = "Touch of Death Pit Push"

    result = _save(variant, export_paragon=True)

    assert result.saved_file_names == ("maxroll_s12_spiritborn_touch_of_death_pit_push",)
    profile_store.prepare_new.assert_called_once_with(file_name=result.saved_file_names[0], profile=result.profile)
    profile_store.save_new.assert_called_once_with(mocker.ANY, source=URL, overwrite=True)
    assert result.selected_variant == "Pit Push"
    assert result.profile.aspect_upgrades == ["accelerating"]
    assert result.paragon is not None
    assert result.paragon.name == "Touch of Death Pit Push"
    add_to_profiles.assert_not_called()


def test_run_adds_every_saved_variant_to_profiles(profile_store, mocker) -> None:
    add_to_profiles = mocker.patch("src.importing.pipeline.add_to_profiles")

    result = _save(_variant("Variant One"), _variant("Variant Two"), add_to_profiles=True)

    assert result.selected_variant == "Variant One"
    assert result.saved_file_names == (
        "maxroll_s12_spiritborn_touch_of_death_variant_one",
        "maxroll_s12_spiritborn_touch_of_death_variant_two",
    )
    assert tuple(call.args[0].file_name for call in profile_store.save_new.call_args_list) == result.saved_file_names
    add_to_profiles.assert_called_once_with(list(result.saved_file_names))


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, ("maxroll_s12_spiritborn_touch_of_death_pit_push", "maxroll_s12_spiritborn_touch_of_death_pit_push_2")),
        ({"custom_file_name": "custom-name"}, ("custom-name_1", "custom-name_2")),
        (
            {"filename_parts": (FilenamePart.SOURCE, FilenamePart.BUILD_TITLE)},
            ("maxroll_touch_of_death", "maxroll_touch_of_death_2"),
        ),
    ],
)
def test_run_disambiguates_variant_file_names(profile_store, options, expected) -> None:
    assert _save(_variant(), _variant(), **options).saved_file_names == expected


def test_run_warns_when_paragon_export_enabled_without_steps(profile_store, caplog) -> None:
    _save(_variant(), export_paragon=True)

    assert "Paragon export enabled, but no paragon data was found" in caplog.text


def test_run_deduplicates_identical_affix_filters(profile_store) -> None:
    result = _save(_variant("Pit Push", ItemType.Ring, ItemType.Ring))

    assert [list(group.root) for group in result.profile.affixes] == [["Ring(x2)"]]


@pytest.mark.parametrize(("charms", "seals"), [(False, False), (False, True), (True, False)])
def test_run_only_saves_enabled_categories_for_each_variant(profile_store, charms: bool, seals: bool) -> None:
    variants = [Variant(charm_filters=[CharmFilterModel()], seal_filters=[SealFilterModel()]) for _ in range(2)]

    _save(*variants, import_charms=charms, import_seals=seals)

    profiles = [call.kwargs["profile"] for call in profile_store.prepare_new.call_args_list]
    assert [(bool(profile.charms), bool(profile.seals)) for profile in profiles] == [(charms, seals)] * 2


def test_invalid_variant_stops_the_batch_before_any_file_changes(mock_ini_loader, mocker, tmp_path, caplog) -> None:
    store = ProfileDocumentStore(profiles_dir=tmp_path, full_dump=False)
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=store)
    add_to_profiles = mocker.patch("src.importing.pipeline.add_to_profiles")
    existing = tmp_path / "build_1.yaml"
    existing.write_text("AspectUpgrades: [accelerating]\n", encoding="utf-8")
    invalid = _variant("Broken")
    invalid.affix_filters[0].min_greater_affix_count = 5

    with pytest.raises(ImportSourceError, match=r"Nothing was imported because build_2 would not load"):
        _save(_variant("Valid"), invalid, custom_file_name="build", add_to_profiles=True)

    assert [path.name for path in tmp_path.iterdir()] == ["build_1.yaml"]
    assert existing.read_text(encoding="utf-8") == "AspectUpgrades: [accelerating]\n"
    add_to_profiles.assert_not_called()
    [error] = [record.message for record in caplog.records if record.levelname == "ERROR"]
    assert "Ring.min_greater_affix_count" in error
