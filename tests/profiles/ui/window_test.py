from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QWidget

import src.profiles.ui.window as window_module
from src.profiles.ui import ProfileEditorWindow

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture
def callbacks(monkeypatch) -> list[Callable[[], None]]:
    callbacks: list[Callable[[], None]] = []
    monkeypatch.setattr(window_module.QTimer, "singleShot", lambda _delay, callback: callbacks.append(callback))
    return callbacks


@pytest.fixture
def tabs(monkeypatch) -> list[str | None]:
    created = []

    class FakeTab(QWidget):
        def __init__(self, initial_profile_name: str | None) -> None:
            super().__init__()
            created.append(initial_profile_name)

        def check_close_save(self) -> bool:
            return created[0] == "saved"

    monkeypatch.setattr(window_module, "ProfileTab", FakeTab)
    return created


def test_closing_before_construction_skips_the_tab(qapp, callbacks, tabs) -> None:
    window = ProfileEditorWindow(profile_name="saved")
    event = QCloseEvent()
    window.closeEvent(event)
    callbacks[0]()
    assert event.isAccepted()
    assert tabs == []


@pytest.mark.parametrize(("profile_name", "accepted"), [("saved", True), ("dirty", False)])
def test_tab_decides_whether_the_window_closes(qapp, callbacks, tabs, fake_settings, profile_name, accepted) -> None:
    fake_settings["maximized"] = False
    window = ProfileEditorWindow(profile_name=profile_name)
    callbacks[0]()
    window.resize(700, 500)
    event = QCloseEvent()
    window.closeEvent(event)
    assert tabs == [profile_name]
    assert event.isAccepted() is accepted
    assert fake_settings["size"] == QSize(700, 500)


def test_window_can_be_forced_maximized_by_parent(qapp, monkeypatch, callbacks, fake_settings) -> None:
    fake_settings["maximized"] = False
    maximized = []
    monkeypatch.setattr(ProfileEditorWindow, "showMaximized", lambda _self: maximized.append(True))

    ProfileEditorWindow(force_maximized=True)

    assert maximized == [True]
