import logging
import threading
from pathlib import Path
from types import SimpleNamespace
lazy from collections.abc import Iterator

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QSystemTrayIcon

import src.app.shell as shell_module
from src.app.shell import UnifiedMainWindow
from src.item.filter import ProfileLoadReport
from src.settings import SettingsLoadError, get_settings

type ModalCall = tuple[str, type[QMainWindow], dict[str, str | bool]]


@pytest.fixture
def window(qapp: QApplication) -> Iterator[UnifiedMainWindow]:
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    QMainWindow.__init__(window)
    yield window
    sip.delete(window)


@pytest.fixture
def modals(window: UnifiedMainWindow, monkeypatch: pytest.MonkeyPatch) -> list[ModalCall]:
    calls: list[ModalCall] = []
    monkeypatch.setattr(window, "isMaximized", lambda: True)
    monkeypatch.setattr(
        window, "_show_singleton_modal", lambda key, factory, **kwargs: calls.append((key, factory, kwargs))
    )
    return calls


def test_status_indicators_show_disabled_running_and_stopped_states(window: UnifiedMainWindow) -> None:
    window.vision_indicator = QLabel(window)
    window.tts_indicator = QLabel(window)

    window.update_vision_status(None)
    window.update_tts_status(True)

    assert window.vision_indicator.text() == "Vision Mode: Disabled (GUI-only)"
    assert "#b0b0b0" in window.vision_indicator.styleSheet()
    assert window.tts_indicator.text() == "TTS: Connected"
    assert "#23fc5d" in window.tts_indicator.styleSheet()

    window.update_vision_status(False)
    assert window.vision_indicator.text() == "Vision Mode: STOPPED"
    assert "#ff4d4d" in window.vision_indicator.styleSheet()


def test_profile_report_is_delivered_through_qt_signal(window: UnifiedMainWindow) -> None:
    received = []
    window.profile_load_report_signal.connect(received.append)

    window.profile_load_report_signal.emit(ProfileLoadReport(skipped=("bad",), message="bad skipped"))

    assert received[0].message == "bad skipped"


def test_settings_error_from_worker_is_delivered_on_gui_thread(
    qapp: QApplication, window: UnifiedMainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    gui_thread = threading.get_ident()
    notification_threads = []
    monkeypatch.setattr(
        window,
        "tray_icon",
        SimpleNamespace(showMessage=lambda *_args: notification_threads.append(threading.get_ident())),
        raising=False,
    )
    window.settings_load_error_signal.connect(window._on_settings_load_error)
    error = SettingsLoadError(Path("params.ini"), ValueError("invalid"))

    worker = threading.Thread(target=window.settings_load_error_signal.emit, args=(error,))
    worker.start()
    worker.join()
    qapp.processEvents()

    assert notification_threads == [gui_thread]


def test_profile_editor_inherits_main_window_maximized_state(
    window: UnifiedMainWindow, modals: list[ModalCall]
) -> None:
    window.open_profile_editor("beta")

    assert modals == [("editor", shell_module.ProfileEditorWindow, {"profile_name": "beta", "force_maximized": True})]


def test_settings_window_inherits_main_window_maximized_state(
    window: UnifiedMainWindow, modals: list[ModalCall], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shell_module, "set_accent_color", lambda _color: None)
    window.open_settings_dialog()

    assert modals == [
        ("config", shell_module.ConfigWindow, {"theme_changed_callback": window.apply_theme, "force_maximized": True})
    ]


def test_closing_restores_later_and_only_removes_the_console_handler(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    store = str(tmp_path / "window.ini")
    monkeypatch.setattr(shell_module, "QSettings", lambda *_: QSettings(store, QSettings.Format.IniFormat))
    monkeypatch.setattr(shell_module, "consume_startup_log_records", list)
    monkeypatch.setattr(get_settings(), "_change_listeners", [])
    monkeypatch.setattr(get_settings(), "_load_error_listeners", [])
    monkeypatch.setattr(get_settings(), "user_dir", tmp_path)
    monkeypatch.setattr(UnifiedMainWindow, "_init_backend", lambda self: setattr(self, "worker", None))
    root_logger = logging.getLogger()
    monkeypatch.setattr(root_logger, "handlers", [])
    monkeypatch.setattr(root_logger, "level", root_logger.level)

    window = UnifiedMainWindow()
    other = logging.NullHandler()
    root_logger.addHandler(other)
    assert window.isMaximized()
    window.showNormal()
    window.resize(900, 700)
    window.tabs.setCurrentIndex(1)
    window.activity_tab.minimize_to_tray_cb.setChecked(True)
    logging.getLogger("test").warning("visible in the log")
    assert "visible in the log" in window.console_output.toPlainText()
    child = window._show_singleton_modal("child", QMainWindow)
    assert window._show_singleton_modal("child", QMainWindow) is child
    child.close = lambda: False
    assert not window.close()
    assert window.console_handler in root_logger.handlers
    del child.close
    window.close()

    assert not child.isVisible()
    assert window.console_handler not in root_logger.handlers
    assert other in root_logger.handlers

    reopened = UnifiedMainWindow()
    assert not reopened.isMaximized()
    assert (reopened.width(), reopened.height()) == (900, 700)
    assert reopened.tabs.currentIndex() == 1
    reopened.show()
    reopened.setWindowState(Qt.WindowState.WindowMinimized)
    qapp.processEvents()
    assert reopened.isHidden()
    reopened._on_tray_icon_activated(QSystemTrayIcon.ActivationReason.Trigger)
    assert reopened.isVisible()
    reopened.close()
