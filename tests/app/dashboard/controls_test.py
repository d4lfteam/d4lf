import typing
from typing import cast

from PyQt6.QtWidgets import QApplication

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

    from src.app.dashboard.core import ActivityLogWidget
from src.app.dashboard.controls import ActivityLogControlsMixin
from src.desktop.widgets import CheckmarkCheckBox


def test_bulk_selection_saves_once_without_individual_toggles(mocker: MockerFixture) -> None:
    _app = QApplication.instance() or QApplication([])
    controls = cast("ActivityLogWidget", ActivityLogControlsMixin())
    controls._checkboxes = {name: CheckmarkCheckBox(name) for name in ("alpha", "beta")}
    toggled = mocker.Mock()
    for box in controls._checkboxes.values():
        box.toggled.connect(toggled)
    save = mocker.Mock()
    controls._save_active_list = save

    controls._set_all(checked=True)
    assert all(box.isChecked() for box in controls._checkboxes.values())
    controls._set_all(checked=False)
    assert not any(box.isChecked() for box in controls._checkboxes.values())
    assert save.call_args_list == [mocker.call(["alpha", "beta"]), mocker.call([])]
    toggled.assert_not_called()


def test_config_changes_refresh_hotkey_grid_only_for_advanced_settings(mocker: MockerFixture) -> None:
    controls = cast("ActivityLogWidget", ActivityLogControlsMixin())
    setup_hotkey_grid = mocker.Mock()
    controls._setup_hotkey_grid = setup_hotkey_grid

    controls._on_config_changed(["general.theme"])
    controls._on_config_changed(["advanced_options.hotkey"])

    setup_hotkey_grid.assert_called_once_with()
