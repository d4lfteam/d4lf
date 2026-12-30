from typing import TYPE_CHECKING, cast

import pytest
from PyQt6.QtCore import QMimeData, QPointF, Qt
from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton

from src.app.dashboard import ActivityLogWidget
from src.app.profile_list import ProfileRow
from src.settings import get_settings

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture

    from src.app.shell import UnifiedMainWindow


class _Window(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.opened: list[str] = []

    def open_profile_editor(self, name: str) -> None:
        self.opened.append(name)

    def open_import_dialog(self) -> None:
        self.opened.append("importer")

    def open_settings_dialog(self) -> None:
        self.opened.append("settings")


@pytest.fixture
def window(qapp: QApplication) -> _Window:
    return _Window()


@pytest.fixture
def dashboard(window: _Window, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ActivityLogWidget:
    settings = get_settings()
    monkeypatch.setattr(settings, "user_dir", tmp_path)
    monkeypatch.setattr(settings, "_change_listeners", [])
    settings.load(notify=False)
    dashboard = ActivityLogWidget(cast("UnifiedMainWindow", window))
    window.setCentralWidget(dashboard)
    window.resize(1000, 800)
    window.show()
    return dashboard


def _badges(dashboard: ActivityLogWidget) -> list[str]:
    return [label.text() for label in dashboard._hotkeys.findChildren(QLabel) if label.objectName() == "key-badge"]


def test_hotkeys_refresh_when_advanced_settings_change(
    dashboard: ActivityLogWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    options = get_settings().advanced_options
    assert options.run_vision_mode.upper() in _badges(dashboard)
    assert "Run Vision Mode" in [label.text() for label in dashboard._hotkeys.findChildren(QLabel)]
    monkeypatch.setitem(options.__dict__, "run_vision_mode", "ctrl+f1")

    dashboard._on_config_changed(["general.theme"])
    assert "CTRL+F1" not in _badges(dashboard)
    dashboard._on_config_changed(["advanced_options.run_vision_mode"])
    assert "CTRL+F1" in _badges(dashboard)


def test_settings_changed_before_startup_show_the_new_hotkeys(window, tmp_path, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "user_dir", tmp_path)
    monkeypatch.setattr(settings, "_change_listeners", [])
    settings.load(notify=False)
    (tmp_path / "params.ini").write_text("[advanced_options]\nrun_vision_mode = ctrl+f9\n", encoding="utf-8")

    assert "CTRL+F9" in _badges(ActivityLogWidget(window))


def test_collapsed_log_can_be_restored(qapp: QApplication, dashboard: ActivityLogWidget) -> None:
    qapp.processEvents()
    assert not dashboard._show_log_button.isVisible()
    dashboard._splitter.moveSplitter(10_000, 1)
    assert dashboard._show_log_button.isVisible()
    dashboard._show_log_button.click()
    assert dashboard._splitter.sizes()[1] > 0
    assert not dashboard._show_log_button.isVisible()


def test_buttons_open_the_importer_and_settings(window: _Window, dashboard: ActivityLogWidget) -> None:
    for button in dashboard.findChildren(QPushButton):
        if button.text() in {"Import Profile", "Settings"}:
            button.click()

    assert window.opened == ["importer", "settings"]


def test_only_profile_rows_can_be_dropped(dashboard: ActivityLogWidget, tmp_path: Path, mocker: MockerFixture) -> None:
    row = ProfileRow(tmp_path / "alpha.yaml", dashboard.profiles, active=False)
    drag_over = mocker.patch.object(dashboard.profiles, "drag_over")
    drop = mocker.patch.object(dashboard.profiles, "drop_row")
    mime = QMimeData()
    details = (Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    enter = QDragEnterEvent(QPointF(5, 6).toPoint(), *details)
    move = QDragMoveEvent(QPointF(5, 6).toPoint(), *details)
    move.ignore()
    enter.ignore()
    dashboard.dragEnterEvent(enter)
    dashboard.dragMoveEvent(move)
    assert not enter.isAccepted()
    drag_over.assert_not_called()

    mocker.patch.object(QDragEnterEvent, "source", return_value=row)
    mocker.patch.object(QDragMoveEvent, "source", return_value=row)
    dashboard.dragEnterEvent(enter)
    dashboard.dragMoveEvent(move)
    dashboard.dropEvent(QDropEvent(QPointF(5, 6), *details))

    assert enter.isAccepted()
    drag_over.assert_called_once_with(row, dashboard.mapToGlobal(QPointF(5, 6).toPoint()))
    drop.assert_called_once_with()
