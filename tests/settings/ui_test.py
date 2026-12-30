import pytest
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QMainWindow, QWidget

import src.settings.ui as window_module
from src.settings.ui import ConfigWindow


@pytest.fixture
def stored(monkeypatch, qapp):
    values = {}

    class FakeSettings:
        def __init__(self, *_args) -> None:
            pass

        def value(self, key, default=None, **kwargs):
            return values.get(key, kwargs.get("defaultValue", default))

        def setValue(self, key, value) -> None:  # ruff:ignore[N802] - mirrors QSettings API
            values[key] = value

    monkeypatch.setattr(window_module, "QSettings", FakeSettings)
    monkeypatch.setattr(window_module, "ConfigTab", lambda **_kwargs: QWidget())
    return values


def test_config_window_can_be_constructed(qapp, isolated_ini_loader) -> None:
    window = ConfigWindow()
    assert window.centralWidget() is not None
    window.close()


@pytest.mark.parametrize(("saved", "forced"), [(True, False), (False, True), (False, False)])
def test_config_window_opens_maximized_when_saved_or_forced(stored, mocker, saved, forced) -> None:
    stored["maximized"] = saved
    maximize = mocker.patch.object(QMainWindow, "showMaximized")

    window = ConfigWindow(force_maximized=forced)

    assert maximize.called is (saved or forced)
    window.deleteLater()


def test_config_window_persists_maximized_state_on_close(stored, monkeypatch) -> None:
    window = ConfigWindow()
    monkeypatch.setattr(window, "isMaximized", lambda: True)
    event = QCloseEvent()
    window.closeEvent(event)

    assert event.isAccepted()
    assert stored == {"maximized": True}
    window.deleteLater()
