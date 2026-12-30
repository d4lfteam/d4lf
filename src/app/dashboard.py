from typing import TYPE_CHECKING, override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSplitter, QVBoxLayout, QWidget

from src.app.profile_list import ProfileList, ProfileRow
from src.desktop.activity import ANSIConsoleWidget
from src.desktop.widgets import CheckmarkCheckBox
from src.settings import IS_HOTKEY_KEY, get_settings

if TYPE_CHECKING:
    from collections.abc import Collection

    from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent

    from src.app.shell import UnifiedMainWindow


class ActivityLogWidget(QWidget):
    def __init__(self, main_window: UnifiedMainWindow) -> None:
        super().__init__(main_window)
        self._config = get_settings()
        self.setAcceptDrops(True)

        self.profiles = ProfileList(main_window.open_profile_editor)
        hotkey_header = QLabel("KEYBOARD SHORTCUTS")
        hotkey_header.setStyleSheet("font-weight: bold; color: #888; letter-spacing: 1px;")
        self._hotkeys = self._create_hotkeys()
        self._hotkey_section = QVBoxLayout()
        self._hotkey_section.addWidget(hotkey_header)
        self._hotkey_section.addWidget(self._hotkeys)
        self._hotkey_section.addStretch()

        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setSpacing(30)
        content_layout.addWidget(self.profiles, stretch=6)
        content_layout.addLayout(self._hotkey_section, stretch=4)

        self.log_viewer = ANSIConsoleWidget()
        self.log_viewer.setObjectName("log-viewer")
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setObjectName("dashboard-splitter")
        self._splitter.addWidget(content)
        self._splitter.addWidget(self.log_viewer)
        self._splitter.setStretchFactor(0, 4)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([500, 100])
        self._splitter.splitterMoved.connect(lambda: self._show_log_button.setVisible(self._splitter.sizes()[1] == 0))

        self._show_log_button = QPushButton("Show Activity Log")
        self._show_log_button.setObjectName("secondary")
        self._show_log_button.hide()
        self._show_log_button.clicked.connect(self._show_log)

        actions = QHBoxLayout()
        import_button = QPushButton("Import Profile")
        import_button.setObjectName("primary")
        import_button.clicked.connect(main_window.open_import_dialog)
        settings_button = QPushButton("Settings")
        settings_button.clicked.connect(main_window.open_settings_dialog)
        for button in (import_button, settings_button):
            button.setFixedSize(130, 34)
            actions.addWidget(button)
        self.minimize_to_tray_cb = CheckmarkCheckBox("Minimize to Tray")
        self.minimize_to_tray_cb.setObjectName("switch")
        actions.addStretch()
        actions.addWidget(self.minimize_to_tray_cb)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        layout.addWidget(self._splitter, stretch=1)
        layout.addWidget(self._show_log_button)
        layout.addLayout(actions)
        # Building the controls can reload the settings, and the listener needs all of them.
        self._config.register_change_listener(self._on_config_changed)

    def _create_hotkeys(self) -> QWidget:
        hotkeys = QWidget()
        grid = QGridLayout(hotkeys)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        options = self._config.advanced_options
        titles = {
            key: meta["title"]
            for key, meta in options.model_json_schema()["properties"].items()
            if meta.get(IS_HOTKEY_KEY) == "True"
        }
        for index, (key, title) in enumerate(titles.items()):
            badge = QLabel(getattr(options, key).upper())
            badge.setObjectName("key-badge")
            item = QHBoxLayout()
            item.addWidget(badge)
            item.addWidget(QLabel(title))
            item.addStretch()
            grid.addLayout(item, *divmod(index, 2))
        return hotkeys

    def _on_config_changed(self, changed_keys: Collection[str]) -> None:
        if any(key.startswith("advanced_options") for key in changed_keys):
            outdated, self._hotkeys = self._hotkeys, self._create_hotkeys()
            self._hotkey_section.replaceWidget(outdated, self._hotkeys)
            outdated.deleteLater()

    def _show_log(self) -> None:
        self._splitter.setSizes([sum(self._splitter.sizes()) - 100, 100])
        self._show_log_button.hide()

    @override
    def dragEnterEvent(self, a0: QDragEnterEvent | None) -> None:
        if a0 is not None and isinstance(a0.source(), ProfileRow):
            a0.acceptProposedAction()

    @override
    def dragMoveEvent(self, a0: QDragMoveEvent | None) -> None:
        if a0 is not None and isinstance(row := a0.source(), ProfileRow):
            self.profiles.drag_over(row, self.mapToGlobal(a0.position().toPoint()))
            a0.acceptProposedAction()

    @override
    def dropEvent(self, a0: QDropEvent | None) -> None:
        self.profiles.drop_row()
        if a0 is not None:
            a0.acceptProposedAction()
