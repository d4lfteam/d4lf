from pathlib import Path

import pytest
from PyQt6.QtWidgets import QMessageBox

from src.profiles import LoadedProfile, ProfileDocumentStore, ProfileModel, TributeFilterModel
from src.profiles.ui.profile import ProfileEditor, ProfileTab

UPGRADES = "AspectUpgrades:\n- accelerating\n"


@pytest.fixture
def folder(tmp_path: Path, mocker, mock_ini_loader) -> Path:
    mocker.patch.object(ProfileDocumentStore, "default", return_value=ProfileDocumentStore(tmp_path, full_dump=False))
    mocker.patch.object(mock_ini_loader.general, "profiles", ["alpha"])
    for name in ("alpha", "beta"):
        (tmp_path / f"{name}.yaml").write_text(UPGRADES, encoding="utf-8")
    return tmp_path


@pytest.fixture
def messages(mocker):
    return mocker.patch.multiple(
        QMessageBox, critical=mocker.DEFAULT, information=mocker.DEFAULT, warning=mocker.DEFAULT
    )


def _editor(tab: ProfileTab) -> ProfileEditor:
    assert tab.model_editor is not None
    return tab.model_editor


def _aspects(tab: ProfileTab) -> list[str]:
    return _editor(tab).profile_model.aspect_upgrades


@pytest.mark.parametrize(
    ("text", "error_title"), [("Affixes: [", None), ("", None), ("- accelerating\n", "Validation Error")]
)
def test_only_validation_errors_show_a_dialog_and_failed_switches_keep_the_profile(
    qapp, folder, messages, caplog, text, error_title
) -> None:
    (folder / "beta.yaml").write_text(text, encoding="utf-8")
    tab = ProfileTab("alpha")
    editor = tab.model_editor

    tab.profile_combo.setCurrentIndex(tab.profile_combo.findData("beta"))

    assert [call.args[1] for call in messages["critical"].call_args_list] == ([error_title] if error_title else [])
    assert ("beta.yaml" in caplog.text) is (error_title is None)
    assert tab.current_profile_name == tab.profile_combo.currentData() == "alpha"
    assert tab.model_editor is editor


def test_initial_then_last_opened_then_active_profile_is_selected(qapp, folder, fake_settings) -> None:
    assert ProfileTab("missing").current_profile_name == "alpha"
    assert ProfileTab("beta").current_profile_name == "beta"
    assert fake_settings["last_opened_profile"] == "beta"
    tab = ProfileTab()
    assert tab.current_profile_name == tab.profile_combo.currentData() == "beta"


def test_controls_are_disabled_without_profiles(qapp, folder) -> None:
    for path in folder.iterdir():
        path.unlink()
    tab = ProfileTab()
    assert tab.profile_combo.itemText(0) == "No profiles found"
    assert not any(control.isEnabled() for control in (tab.profile_combo, tab.save_button, tab.refresh_button))
    assert tab.check_close_save()


def test_undo_reloads_the_saved_profile(qapp, folder, click) -> None:
    tab = ProfileTab("alpha")
    _aspects(tab).append("snowveiled")
    click(tab, "Undo Changes")
    assert _aspects(tab) == ["accelerating"]
    assert tab.check_close_save()


def test_save_writes_profile_with_backup_and_clears_dirty_state(qapp, folder, messages, click) -> None:
    tab = ProfileTab("alpha")
    editor = _editor(tab)
    _aspects(tab).append("snowveiled")
    editor.tributes_tab.tributes.name.append("tribute_of_harmony")

    click(tab, "Save")

    assert messages["information"].call_args.args[1:] == ("Info", "Profile saved successfully to alpha.yaml")
    saved = ProfileDocumentStore(folder, full_dump=False).load(folder / "alpha.yaml").profile
    assert saved.aspect_upgrades == ["accelerating", "snowveiled"]
    assert (folder / "backups" / "alpha_original.yaml").read_text(encoding="utf-8") == UPGRADES
    assert tab.model_editor is editor
    assert tab.check_close_save()
    editor.tributes_tab.tributes.name.clear()
    assert editor.get_current_model().tributes == TributeFilterModel()


@pytest.mark.parametrize("reply", [QMessageBox.StandardButton.Save, QMessageBox.StandardButton.Discard])
def test_coerced_values_are_only_saved_after_confirmation(qapp, folder, messages, reply) -> None:
    messages["warning"].return_value = reply
    (folder / "alpha.yaml").write_text("Affixes:\n- Ring:\n    uniqueAspect: [ancients_oath]\n", encoding="utf-8")
    before = (folder / "alpha.yaml").read_text(encoding="utf-8")
    tab = ProfileTab("alpha")
    editor = _editor(tab)
    aspect = editor.profile_model.affixes[0].root["Ring"].unique_aspect[0]
    aspect.name = "Fractured Winterglass"

    tab.save_yaml()

    if reply == QMessageBox.StandardButton.Save:
        assert "fractured_winterglass" in (folder / "alpha.yaml").read_text(encoding="utf-8")
        assert tab.model_editor is not editor
        ring = _editor(tab).profile_model.affixes[0].root["Ring"]
        assert ring.unique_aspect[0].name == "fractured_winterglass"
        assert tab.check_close_save()
    else:
        assert messages["information"].call_args.args[1:] == ("Info", "Profile not saved.")
        assert (folder / "alpha.yaml").read_text(encoding="utf-8") == before
        assert tab.model_editor is editor


@pytest.mark.parametrize("cause", [None, OSError("unknown disk"), RuntimeError("unknown failure")])
def test_failed_save_reports_the_error_and_keeps_the_file(qapp, folder, messages, mocker, cause) -> None:
    tab = ProfileTab("alpha")
    if cause is None:
        _aspects(tab).append("unknown")
    else:
        mocker.patch.object(ProfileDocumentStore, "save_existing", side_effect=cause)

    tab.save_yaml()

    title, message = messages["critical"].call_args.args[1:]
    assert title == "Error"
    assert message.startswith("Failed to save profile: ")
    assert "unknown" in message
    assert (folder / "alpha.yaml").read_text(encoding="utf-8") == UPGRADES


@pytest.mark.parametrize(
    ("reply", "closes", "saved"),
    [
        (QMessageBox.StandardButton.Yes, True, True),
        (QMessageBox.StandardButton.No, True, False),
        (QMessageBox.StandardButton.Cancel, False, False),
    ],
)
def test_closing_with_unsaved_changes_asks_first(qapp, folder, messages, reply, closes, saved) -> None:
    tab = ProfileTab("alpha")
    _aspects(tab).append("snowveiled")
    messages["warning"].return_value = reply

    assert tab.check_close_save() is closes
    assert ("snowveiled" in (folder / "alpha.yaml").read_text(encoding="utf-8")) is saved


def test_closing_is_refused_when_saving_fails(qapp, folder, messages, mocker) -> None:
    tab = ProfileTab("alpha")
    _aspects(tab).append("snowveiled")
    messages["warning"].return_value = QMessageBox.StandardButton.Yes
    mocker.patch.object(ProfileDocumentStore, "save_existing", side_effect=OSError("disk full"))

    assert not tab.check_close_save()
    assert _aspects(tab) == ["accelerating", "snowveiled"]


def test_sections_load_when_selected(qapp) -> None:
    editor = ProfileEditor(LoadedProfile(Path("alpha.yaml"), ProfileModel(name="alpha")))
    assert [tab.loaded for _, tab in editor.sections] == [True] + [False] * 6
    for index, (_, tab) in enumerate(editor.sections):
        editor.setCurrentIndex(index)
        assert tab.loaded


def test_tributes_are_only_attached_when_they_contain_rules(qapp) -> None:
    editor = ProfileEditor(LoadedProfile(Path("alpha.yaml"), ProfileModel(name="alpha")))
    assert editor.get_current_model() == ProfileModel(name="alpha")

    editor.tributes_tab.tributes.name.append("tribute_of_harmony")
    assert editor.get_current_model().tributes == TributeFilterModel(name=["harmony"])
    editor.tributes_tab.tributes.name.clear()
    assert editor.get_current_model().tributes is None

    explicit = ProfileModel(name="alpha", tributes=TributeFilterModel())
    assert (
        ProfileEditor(LoadedProfile(Path("alpha.yaml"), explicit)).get_current_model().tributes == TributeFilterModel()
    )
