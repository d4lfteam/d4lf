import logging
import sys
from typing import TYPE_CHECKING, override

from PyQt6.QtCore import QEvent, QPoint, QSettings, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent, QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QTabWidget,
    QWidget,
)

from src import __version__
from src.app.backend import BackendWorker
from src.app.dashboard import ActivityLogWidget
from src.desktop import DISCORD_ICON, GITHUB_ICON, ICON_PATH
from src.desktop.activity import ANSIConsoleWidget, QtLogHandler
from src.desktop.themes import DARK_THEME_TEMPLATE, LIGHT_THEME_TEMPLATE
from src.desktop.widgets import set_accent_color
from src.logger import apply_settings as apply_logging_settings
from src.logger import consume_startup_log_records, remove_transient_gui_handlers
from src.loot import get_filter_colors
from src.settings import LOG_LEVEL_SETTING_KEYS, SettingsLoadError, get_settings
lazy from src.importing import create_importer_window
lazy from src.profiles.ui import ProfileEditorWindow
lazy from src.settings.ui import ConfigWindow

if sys.platform == "win32":
    from src import perception
    from src.item.filter import Filter
if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from src.item.filter import ProfileLoadReport

LOGGER = logging.getLogger(__name__)


def _show_status(indicator: QLabel, name: str, state: bool | None, on_text: str, off_text: str) -> None:
    if state is None:
        text, color = "Disabled (GUI-only)", "#b0b0b0"
    else:
        text, color = (on_text, "#23fc5d") if state else (off_text, "#ff4d4d")
    indicator.setText(f"{name}: {text}")
    indicator.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 10pt;")


class UnifiedMainWindow(QMainWindow):
    profile_load_report_signal = pyqtSignal(object)
    settings_load_error_signal = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.profile_load_report_signal.connect(self._on_profile_load_report)
        self.settings_load_error_signal.connect(self._on_settings_load_error)
        self._child_windows: dict[str, QMainWindow] = {}
        self._config = get_settings()
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.apply_theme()
        self._setup_logging()
        self._setup_ui()
        self._setup_tray()
        self._config.register_load_error_listener(self.settings_load_error_signal.emit)
        self._init_backend()
        self.restore_geometry()
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_dashboard_status)
        self._status_timer.start(500)

    def _setup_logging(self) -> None:
        root_logger = logging.getLogger()
        remove_transient_gui_handlers(root_logger)
        self.console_handler = QtLogHandler()
        self.console_handler.name = "QT_CONSOLE"
        root_logger.addHandler(self.console_handler)
        apply_logging_settings(self._config.advanced_options)
        self._config.register_change_listener(self._on_config_changed_log_level)

    def _on_settings_load_error(self, error: SettingsLoadError) -> None:
        self.tray_icon.showMessage(
            "D4LF settings reload failed",
            f"Could not reload {error.config_path.name}; see the Activity log ({error.log_path}).",
            QSystemTrayIcon.MessageIcon.Warning,
            10000,
        )

    def _on_config_changed_log_level(self, changed_keys: frozenset[str]) -> None:
        if LOG_LEVEL_SETTING_KEYS.isdisjoint(changed_keys):
            return
        adv = self._config.advanced_options
        apply_logging_settings(adv)
        LOGGER.info(
            "Updated log settings (Level: %s, Tech: %s, TS: %s)",
            adv.log_lvl.value.upper(),
            adv.technical_log_info,
            adv.log_timestamp,
        )

    def _setup_ui(self) -> None:
        self.setWindowTitle(f"D4LF - Diablo 4 Loot Filter v{__version__}")
        self.setMinimumSize(800, 600)
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.activity_tab = ActivityLogWidget(self)
        self.console_output = ANSIConsoleWidget()
        self.tabs.addTab(self.activity_tab, "Dashboard")
        self.tabs.addTab(self.console_output, "Full Logs")
        self._setup_tab_corner_widgets()
        self.console_handler.log_signal.connect(self.console_output.append_ansi_text)
        self.console_handler.log_signal.connect(self.activity_tab.log_viewer.append_ansi_text)
        rule = "═" * 79
        self.console_output.append_ansi_text(f"{rule}\nD4LF - Diablo 4 Loot Filter\n{rule}")
        self.console_output.append_ansi_text("")
        for record in consume_startup_log_records():
            if (
                logging.getLogger(record.name).isEnabledFor(record.levelno)
                and record.levelno >= self.console_handler.level
            ):
                self.console_handler.handle(record)

    def _setup_tab_corner_widgets(self) -> None:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 15, 0)
        layout.setSpacing(15)
        self.vision_indicator = QLabel()
        self.tts_indicator = QLabel()
        initial_state = False if sys.platform == "win32" else None
        self.update_vision_status(initial_state)
        self.update_tts_status(initial_state)
        layout.addWidget(self.vision_indicator)
        layout.addWidget(self.tts_indicator)
        for icon, url in (
            (DISCORD_ICON, "https://discord.gg/YyzaPhAN6T"),
            (GITHUB_ICON, "https://github.com/d4lfteam/d4lf"),
        ):
            layout.addWidget(self._create_social_button(icon, url))
        self.tabs.setCornerWidget(container, Qt.Corner.TopRightCorner)

    def _create_social_button(self, icon_path: Path, url: str) -> QPushButton:
        btn = QPushButton(QIcon(str(icon_path)), "")
        btn.setIconSize(QSize(24, 24))
        btn.setFixedSize(30, 30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(url)
        btn.setStyleSheet(
            "QPushButton { background-color: transparent; border: none; } QPushButton:hover { background-color: #333; border-radius: 4px; }"
        )
        btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
        return btn

    def _refresh_dashboard_status(self) -> None:
        self.update_tts_status(perception.is_connected() if sys.platform == "win32" else None)
        if self.worker and self.worker.script_handler:
            self.update_vision_status(self.worker.script_handler.vision_mode.running())

    def update_vision_status(self, is_running: bool | None) -> None:
        _show_status(self.vision_indicator, "Vision Mode", is_running, "RUNNING", "STOPPED")

    def update_tts_status(self, connected: bool | None) -> None:
        _show_status(self.tts_indicator, "TTS", connected, "Connected", "Disconnected")

    def _init_backend(self) -> None:
        if sys.platform != "win32":
            self._backend_thread = None
            self.worker = None
            return
        Filter().register_profile_failure_listener(self.profile_load_report_signal.emit)
        self._backend_thread = QThread()
        self.worker = BackendWorker()
        self.worker.moveToThread(self._backend_thread)
        self._backend_thread.started.connect(self.worker.run)
        self.worker.finished.connect(self._backend_thread.quit)
        self._backend_thread.start()

    def _on_profile_load_report(self, report: ProfileLoadReport) -> None:
        self.tray_icon.showMessage("D4LF profile loading", report.message, QSystemTrayIcon.MessageIcon.Warning, 10000)

    def _show_singleton_modal[**P](
        self, key: str, window_class: Callable[P, QMainWindow], *args: P.args, **kwargs: P.kwargs
    ) -> QMainWindow:
        existing_window = self._child_windows.get(key)
        if existing_window is not None and existing_window.isVisible():
            existing_window.raise_()
            existing_window.activateWindow()
            return existing_window
        win = window_class(*args, **kwargs)
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        win.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._child_windows[key] = win
        win.destroyed.connect(lambda: self._child_windows.pop(key, None))
        win.show()
        return win

    def open_import_dialog(self) -> None:
        set_accent_color(get_filter_colors().matched)
        self._show_singleton_modal(
            "importer", create_importer_window, on_import_completed=self.activity_tab.profiles.refresh
        )

    def open_settings_dialog(self) -> None:
        set_accent_color(get_filter_colors().matched)
        self._show_singleton_modal(
            "config", ConfigWindow, theme_changed_callback=self.apply_theme, force_maximized=self.isMaximized()
        )

    def open_profile_editor(self, profile_name: str | None = None) -> None:
        self._show_singleton_modal(
            "editor", ProfileEditorWindow, profile_name=profile_name, force_maximized=self.isMaximized()
        )

    def apply_theme(self) -> None:
        theme_name = get_settings().general.theme
        accent_color = get_filter_colors().matched
        set_accent_color(accent_color)
        template = DARK_THEME_TEMPLATE if theme_name == "dark" else LIGHT_THEME_TEMPLATE
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(template.replace("{accent}", accent_color))

    def _setup_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(QIcon(str(ICON_PATH)))
        tray_menu = QMenu()
        restore_action = QAction("Restore", tray_menu)
        tray_menu.addAction(restore_action)
        restore_action.triggered.connect(self._restore_from_tray)
        tray_menu.addSeparator()
        exit_action = QAction("Exit", tray_menu)
        tray_menu.addAction(exit_action)
        exit_action.triggered.connect(self.close)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_icon_activated)
        self.tray_icon.setToolTip("D4 Loot Filter")
        self.tray_icon.show()

    def _on_tray_icon_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()

    def restore_geometry(self) -> None:
        settings = QSettings("d4lf", "mainwindow")
        size = settings.value("size", QSize(1000, 800))
        pos = settings.value("pos", QPoint(100, 100))
        maximized = settings.value("maximized", defaultValue=True, type=bool)
        self.resize(size)
        self.move(pos)
        if maximized:
            self.showMaximized()
        self.tabs.setCurrentIndex(settings.value("selected_tab", 0, int))
        self.activity_tab.minimize_to_tray_cb.setChecked(
            settings.value("minimize_to_tray", False, type=bool)  # ruff:ignore[FBT003]
        )

    def save_geometry(self) -> None:
        settings = QSettings("d4lf", "mainwindow")
        if not self.isMaximized():
            settings.setValue("size", self.size())
            settings.setValue("pos", self.pos())
        settings.setValue("maximized", self.isMaximized())
        settings.setValue("selected_tab", self.tabs.currentIndex())
        settings.setValue("minimize_to_tray", self.activity_tab.minimize_to_tray_cb.isChecked())

    @override
    def changeEvent(self, a0: QEvent | None) -> None:
        if (
            a0 is not None
            and a0.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self.activity_tab.minimize_to_tray_cb.isChecked()
        ):
            self.hide()
        super().changeEvent(a0)

    @override
    def closeEvent(self, a0: QCloseEvent | None) -> None:
        if not all(window.close() for window in list(self._child_windows.values())):
            if a0 is not None:
                a0.ignore()
            return
        self.save_geometry()
        logging.getLogger().removeHandler(self.console_handler)
        super().closeEvent(a0)
