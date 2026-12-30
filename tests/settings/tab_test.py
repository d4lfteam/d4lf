import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QCheckBox, QLineEdit, QMessageBox

from src.settings import SettingsCategory
from src.settings.tab import ConfigTab
from src.settings.widgets import HotkeyListenerDialog, QChestTabWidget, QHotkeyWidget


@pytest.fixture
def tab(qapp, isolated_ini_loader):
    config_tab = ConfigTab()
    yield config_tab
    config_tab.close()


def test_loot_filter_override_switches_explain_mythic_behavior(tab: ConfigTab) -> None:
    for key in ("equipment", "sigils", "tributes", "seals", "charms"):
        tooltip = tab.rows["general", f"filter_{key}"].control.toolTip()
        assert "all" in tooltip
        assert "skipped" in tooltip
        assert "including Mythic" in tooltip
        assert "always kept" in tooltip


def test_save_rejects_invalid_value_and_restores_control(tab: ConfigTab, isolated_ini_loader, monkeypatch) -> None:
    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, text: errors.append(text))
    model = isolated_ini_loader.advanced_options
    control = tab.rows["advanced_options", "fast_vision_mode_coordinates"].control
    assert isinstance(control, QLineEdit)
    control.setText("1 2 3")

    assert not tab.save("advanced_options", "fast_vision_mode_coordinates", "1 2 3")

    assert control.text() == "None"
    assert model.fast_vision_mode_coordinates is None
    assert len(errors) == 1


def test_saving_max_stash_tabs_refreshes_chest_tab_checkboxes(tab: ConfigTab, isolated_ini_loader) -> None:
    chest_tabs = tab.rows["general", "check_chest_tabs"].control
    assert isinstance(chest_tabs, QChestTabWidget)
    assert len(chest_tabs.all_checkboxes) == 7

    assert tab.save("general", "max_stash_tabs", "6")

    assert len(chest_tabs.all_checkboxes) == 6
    assert isolated_ini_loader.general.max_stash_tabs == 6


def _chest_tabs(tab: ConfigTab) -> list[bool]:
    control = tab.rows["general", "check_chest_tabs"].control
    assert isinstance(control, QChestTabWidget)
    return [box.isChecked() for box in control.all_checkboxes]


def test_global_reset_shows_the_default_chest_tabs(tab: ConfigTab, isolated_ini_loader) -> None:
    tab.save("general", "max_stash_tabs", "6")
    assert _chest_tabs(tab) == [True, True, False, False, False, False]

    tab._perform_global_reset()

    assert isolated_ini_loader.general.max_stash_tabs == 7
    assert _chest_tabs(tab) == [True, True, False, False, False, False, False]


def test_external_reload_updates_open_controls_without_writing_the_file(tab: ConfigTab, isolated_ini_loader) -> None:
    params = isolated_ini_loader.user_dir / "params.ini"
    contents = "[general]\nmax_stash_tabs = 6\ncheck_chest_tabs = 2\nmark_as_favorite = false\n"
    params.write_text(contents, encoding="utf-8")

    isolated_ini_loader.reload_if_changed()

    favorite = tab.rows["general", "mark_as_favorite"].control
    assert isinstance(favorite, QCheckBox)
    assert not favorite.isChecked()
    assert _chest_tabs(tab) == [False, True, False, False, False, False]
    assert params.read_text(encoding="utf-8") == contents

    favorite.setChecked(True)
    assert isolated_ini_loader.general.mark_as_favorite is True


def test_deleted_tab_stops_listening(qapp, isolated_ini_loader) -> None:
    config_tab = ConfigTab()
    assert len(isolated_ini_loader._change_listeners) == 1

    sip.delete(config_tab)

    assert isolated_ini_loader._change_listeners == []


def test_changing_theme_setting_notifies_callback(qapp, isolated_ini_loader) -> None:
    calls: list[None] = []
    config_tab = ConfigTab(theme_changed_callback=lambda: calls.append(None))

    config_tab.save("general", "colorblind_mode", "False")
    assert calls == []
    config_tab.save("general", "colorblind_mode", "True")
    assert calls == [None]
    config_tab._perform_global_reset()
    assert calls == [None, None]
    config_tab.close()


def test_search_hides_non_matching_rows_and_restores_them(tab: ConfigTab) -> None:
    tab.search_input.setText("colorblind")

    assert not tab.rows["general", "colorblind_mode"].label.isHidden()
    assert tab.rows["general", "mark_as_favorite"].label.isHidden()
    assert tab.nav_list.isHidden()

    tab.search_input.setText("")

    assert all(not row.label.isHidden() for row in tab.rows.values())
    assert not tab.nav_list.isHidden()


def test_reset_category_restores_defaults_of_that_category_only(tab: ConfigTab, isolated_ini_loader) -> None:
    hotkey_row = next(row for row in tab.rows.values() if row.group is tab._group_boxes[SettingsCategory.HOTKEYS])
    other_row = tab.rows["general", "mark_as_favorite"]
    model = isolated_ini_loader.section_models[hotkey_row.section]
    tab.save("general", "max_stash_tabs", "6")
    default = getattr(model, hotkey_row.key)
    tab.save(hotkey_row.section, hotkey_row.key, "f3")
    tab.save("general", "mark_as_favorite", "False")

    tab._reset_current_category(SettingsCategory.HOTKEYS)

    assert getattr(model, hotkey_row.key) == default
    assert isolated_ini_loader.general.mark_as_favorite is False
    assert len(_chest_tabs(tab)) == 6
    assert other_row.group is not hotkey_row.group


def test_hotkey_edit_rejects_duplicate_and_global_reset_restores_default(
    tab: ConfigTab, isolated_ini_loader, mocker
) -> None:
    button = tab.rows["advanced_options", "run_filter"].control
    assert isinstance(button, QHotkeyWidget)
    default = button.text()
    error = mocker.patch.object(QMessageBox, "critical")
    hotkey = isolated_ini_loader.advanced_options.exit_key

    def choose(picker: HotkeyListenerDialog) -> int:
        picker.hotkey = hotkey
        return 1

    mocker.patch.object(HotkeyListenerDialog, "exec", choose)
    button.click()
    error.assert_called_once()
    assert button.text() == isolated_ini_loader.advanced_options.run_filter == default

    hotkey = "f3"
    button.click()
    assert button.text() == isolated_ini_loader.advanced_options.run_filter == "f3"
    tab._perform_global_reset()
    assert button.text() == isolated_ini_loader.advanced_options.run_filter == default
