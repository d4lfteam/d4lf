import threading
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow

import src.app.shell as shell_module
from src.app.lifecycle import UnifiedWindowLifecycle
from src.app.shell import UnifiedMainWindow
from src.item.filter import ProfileLoadReport
from src.settings import SettingsLoadError


def test_shell_uses_application_window_lifecycle() -> None:
    assert issubclass(UnifiedMainWindow, UnifiedWindowLifecycle)


def test_status_indicators_show_disabled_running_and_stopped_states() -> None:
    app = QApplication.instance() or QApplication([])
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    QMainWindow.__init__(window)
    window.vision_indicator = QLabel(window)
    window.tts_indicator = QLabel(window)

    window.update_vision_status(None)
    window.update_tts_status(True)
    app.processEvents()

    assert window.vision_indicator.text() == "Vision Mode: Disabled (GUI-only)"
    assert "#b0b0b0" in window.vision_indicator.styleSheet()
    assert window.tts_indicator.text() == "TTS: Connected"
    assert "#23fc5d" in window.tts_indicator.styleSheet()

    window.update_vision_status(False)
    assert window.vision_indicator.text() == "Vision Mode: STOPPED"
    assert "#ff4d4d" in window.vision_indicator.styleSheet()
    window.deleteLater()


def test_profile_report_is_delivered_through_qt_signal() -> None:
    app = QApplication.instance() or QApplication([])
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    QMainWindow.__init__(window)
    received = []
    window.profile_load_report_signal.connect(received.append)

    window.profile_load_report_signal.emit(ProfileLoadReport(skipped=("bad",), message="bad skipped"))
    app.processEvents()

    assert received[0].message == "bad skipped"
    window.deleteLater()


def test_settings_error_from_worker_is_delivered_on_gui_thread(monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    QMainWindow.__init__(window)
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
    app.processEvents()

    assert notification_threads == [gui_thread]
    window.deleteLater()


def test_profile_editor_inherits_main_window_maximized_state(monkeypatch) -> None:
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    monkeypatch.setattr(window, "isMaximized", lambda: True)
    calls = []
    monkeypatch.setattr(
        window,
        "_show_singleton_modal",
        lambda key, window_factory, **kwargs: calls.append((key, window_factory, kwargs)),
    )

    window.open_profile_editor("beta")

    assert calls == [("editor", shell_module.ProfileEditorWindow, {"profile_name": "beta", "force_maximized": True})]


def test_settings_window_inherits_main_window_maximized_state(monkeypatch) -> None:
    window = UnifiedMainWindow.__new__(UnifiedMainWindow)
    monkeypatch.setattr(window, "isMaximized", lambda: True)
    monkeypatch.setattr(window, "apply_theme", lambda: None)
    calls = []
    monkeypatch.setattr(
        window,
        "_show_singleton_modal",
        lambda key, window_factory, **kwargs: calls.append((key, window_factory, kwargs)),
    )
    monkeypatch.setattr(shell_module, "set_accent_color", lambda _color: None)
    monkeypatch.setattr(shell_module, "get_filter_colors", lambda: SimpleNamespace(matched="#fff"))

    window.open_settings_dialog()

    assert calls == [
        ("config", shell_module.ConfigWindow, {"theme_changed_callback": window.apply_theme, "force_maximized": True})
    ]
