import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

from PyQt6.QtCore import QMimeData, QPoint, QSignalBlocker, Qt
from PyQt6.QtGui import QDrag, QMouseEvent
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.desktop.widgets import CheckmarkCheckBox
from src.profiles import ProfileDocumentError, ProfileDocumentStore
from src.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

LOGGER = logging.getLogger(__name__)

SCROLL_MARGIN = 40


def _summarize(path: Path) -> str:
    try:
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        model = ProfileDocumentStore.default().load(path).profile
    except OSError, ProfileDocumentError:
        return f"Path: {path}\n(Could not parse profile details)"

    item_types = {
        str(item_type)
        for group in model.affixes
        for item_filter in group.root.values()
        for item_type in item_filter.item_type
    }
    lines = (
        (True, f"Last Modified: {modified:%Y-%m-%d %H:%M}"),
        (bool(item_types), f"📦 Items: {', '.join(sorted(item_types))}"),
        (bool(model.affixes), f"🔍 Affix Filters: {len(model.affixes)}"),
        (bool(model.aspect_upgrades), f"✨ Aspect Upgrades: {len(model.aspect_upgrades)}"),
        (bool(model.global_uniques), f"💎 Global Uniques: {len(model.global_uniques)}"),
        (bool(model.sigils), "📜 Sigils: Included"),
        (bool(model.tributes), "🏆 Tributes: Included"),
        (model.paragon is not None, "🔱 Paragon Overlay: Data Found"),
    )
    return "\n".join(text for present, text in lines if present)


def _row_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("row-action-btn")
    button.setFlat(True)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class _DragHandle(QPushButton):
    def __init__(self, start_drag: Callable[[QPoint], None]) -> None:
        super().__init__("⠿")
        self._start_drag = start_drag
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    @override
    def mouseMoveEvent(self, a0: QMouseEvent | None) -> None:
        if a0 is not None and a0.buttons() == Qt.MouseButton.LeftButton:
            self._start_drag(self.mapToGlobal(a0.position().toPoint()))


class ProfileRow(QWidget):
    def __init__(self, path: Path, profiles: ProfileList, *, active: bool) -> None:
        super().__init__()
        self.name = path.stem
        self.setObjectName("profile-row")
        # Qt ignores stylesheet backgrounds on QWidget subclasses by default.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        self._expand_button = _row_button("▶")
        self._expand_button.clicked.connect(self._toggle_summary)
        self.checkbox = CheckmarkCheckBox(self.name.replace("_", " "))
        self.checkbox.setChecked(active)
        self.checkbox.stateChanged.connect(profiles.save_active)
        edit_button = _row_button("Edit")
        edit_button.setToolTip("Edit Profile")
        edit_button.clicked.connect(lambda: profiles.edit_profile(self.name))
        delete_button = _row_button("Delete")
        delete_button.setObjectName("delete-profile-btn")
        delete_button.setToolTip("Delete Profile")
        delete_button.clicked.connect(lambda: profiles.delete_profile(self.name))

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(5)
        header.addWidget(self._expand_button)
        header.addWidget(_DragHandle(lambda position: profiles.drag_row(self, position)))
        header.addWidget(self.checkbox)
        header.addStretch()
        header.addWidget(edit_button)
        header.addWidget(delete_button)

        self._path = path
        self._summary = QLabel()
        self._summary.setObjectName("description-label")
        self._summary.setContentsMargins(30, 2, 10, 8)
        self._summary.setWordWrap(True)
        self._summary.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(0)
        layout.addLayout(header)
        layout.addWidget(self._summary)

    def _toggle_summary(self) -> None:
        expand = self._summary.isHidden()
        if expand:
            self._summary.setText(_summarize(self._path))
        self._summary.setVisible(expand)
        self._expand_button.setText("▼" if expand else "▶")


class ProfileList(QWidget):
    def __init__(self, edit_profile: Callable[[str], None]) -> None:
        super().__init__()
        self.edit_profile = edit_profile
        self._config = get_settings()
        self._rows: list[ProfileRow] = []

        header = QLabel("ACTIVE PROFILES")
        header.setStyleSheet("font-weight: bold; color: #888; letter-spacing: 1px;")
        usage = QLabel(
            "Toggle profiles to enable them. Drag <b>⠿</b> to set priority; "
            "the top profile determines affix highlighting."
        )
        usage.setWordWrap(True)
        usage.setObjectName("profile-help")

        self._empty_label = QLabel("No Profiles found. Please import a profile below.")
        self._empty_label.setStyleSheet("color: #888; font-style: italic; padding: 20px;")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._container = QWidget()
        self._row_layout = QVBoxLayout(self._container)
        self._row_layout.setSpacing(0)
        self._row_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._row_layout.addWidget(self._empty_label)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(self._container)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        for text, checked in (("Enable All", True), ("Disable All", False)):
            button = QPushButton(text)
            button.clicked.connect(lambda _, checked=checked: self._set_all(checked=checked))
            buttons.addWidget(button)
        buttons.addStretch()

        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍 Filter profiles...")
        self._search.textChanged.connect(self._filter_rows)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(header)
        layout.addWidget(usage)
        layout.addWidget(self._scroll)
        layout.addLayout(buttons)
        layout.addWidget(self._search)
        self.refresh()

    def refresh(self) -> None:
        for row in self._rows:
            self._row_layout.removeWidget(row)
            row.deleteLater()

        paths = {path.stem: path for path in (self._config.user_dir / "profiles").glob("*.y*ml")}
        active = [name for name in self._config.general.profiles if name in paths]
        inactive = sorted(paths.keys() - active, key=str.lower)
        self._rows = [ProfileRow(paths[name], self, active=name in active) for name in active + inactive]
        for row in self._rows:
            self._row_layout.addWidget(row)
        self._empty_label.setVisible(not self._rows)
        self._filter_rows()

    def _filter_rows(self) -> None:
        query = self._search.text().lower()
        for row in self._rows:
            row.setVisible(query in row.name.lower())
        self._update_striping()

    def _update_striping(self) -> None:
        for index, row in enumerate(row for row in self._rows if not row.isHidden()):
            row.setProperty("alt", index % 2 == 0)
            if style := row.style():
                style.polish(row)

    def save_active(self) -> None:
        active = [row.name for row in self._rows if row.checkbox.isChecked()]
        self._config.save_value("general", "profiles", ",".join(active))

    def _set_all(self, *, checked: bool) -> None:
        for row in self._rows:
            with QSignalBlocker(row.checkbox):
                row.checkbox.setChecked(checked)
        self.save_active()

    def delete_profile(self, name: str) -> None:
        message = QMessageBox(self)
        message.setIcon(QMessageBox.Icon.Warning)
        message.setWindowTitle("Delete Profile")
        message.setText(f"Are you sure you want to permanently delete the profile '{name}'?")
        message.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if message.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            for extension in (".yaml", ".yml"):
                (self._config.user_dir / "profiles" / f"{name}{extension}").unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Failed to delete profile %s", name)
            return
        active = self._config.general.profiles
        if name in active:
            remaining = ",".join(profile for profile in active if profile != name)
            self._config.save_value("general", "profiles", remaining)
        self.refresh()

    def drag_row(self, row: ProfileRow, position: QPoint) -> None:
        mime = QMimeData()
        mime.setText(row.name)
        drag = QDrag(row)
        drag.setMimeData(mime)
        drag.setPixmap(row.grab())
        drag.setHotSpot(row.mapFromGlobal(position))
        opacity = QGraphicsOpacityEffect()
        opacity.setOpacity(0.3)
        row.setGraphicsEffect(opacity)
        self._drop_indicator = QFrame()
        self._drop_indicator.setObjectName("drop-indicator")
        self._drop_indicator.setFixedHeight(2)
        self._row_layout.insertWidget(self._row_layout.indexOf(row), self._drop_indicator)
        drag.exec(Qt.DropAction.MoveAction)
        row.setGraphicsEffect(None)
        self._drop_indicator.deleteLater()

    def drag_over(self, row: ProfileRow, position: QPoint) -> None:
        viewport, scroll_bar = self._scroll.viewport(), self._scroll.verticalScrollBar()
        if viewport is not None and scroll_bar is not None:
            viewport_y = viewport.mapFromGlobal(position).y()
            if viewport_y < SCROLL_MARGIN:
                scroll_bar.setValue(scroll_bar.value() - 10)
            elif viewport_y > viewport.height() - SCROLL_MARGIN:
                scroll_bar.setValue(scroll_bar.value() + 10)

        y = self._container.mapFromGlobal(position).y()
        current = self._rows.index(row)
        for index, target in enumerate(self._rows):
            middle = target.geometry().center().y()
            if (index > current and y > middle) or (index < current and y < middle):
                self._rows.insert(index, self._rows.pop(current))
                layout_index = self._row_layout.indexOf(target)
                self._row_layout.insertWidget(layout_index, self._drop_indicator)
                self._row_layout.insertWidget(layout_index, row)
                break

    def drop_row(self) -> None:
        self.save_active()
        self._update_striping()
