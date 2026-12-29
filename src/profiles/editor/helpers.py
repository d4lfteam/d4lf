from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from src.desktop.widgets import IgnoreScrollWheelComboBox

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


def create_readonly_line_edit() -> QLineEdit:
    line_edit = QLineEdit()
    line_edit.setReadOnly(True)
    line_edit.setMinimumWidth(360)
    line_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line_edit


def create_auto_sync_checkbox() -> QCheckBox:
    checkbox = QCheckBox("Auto Sync")
    checkbox.setToolTip(
        "When checked: Min Greater Affixes automatically matches the number of affixes marked as 'want greater'\n"
        "When unchecked: You can manually set Min Greater Affixes to any value"
    )
    return checkbox


def refresh_widget_style(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


def header_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("affixHeaderLabel", True)  # ruff:ignore[FBT003]
    refresh_widget_style(label)
    return label


def create_picker_row(line_edit: QLineEdit, on_edit: Callable[[], None]) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.addWidget(line_edit)
    edit_button = QPushButton("...")
    edit_button.setMaximumWidth(40)
    edit_button.clicked.connect(on_edit)
    layout.addWidget(edit_button)
    layout.addStretch()
    return layout


def searchable_combo(items: Iterable[str] = (), *, match_contains: bool = False) -> IgnoreScrollWheelComboBox:
    combo = IgnoreScrollWheelComboBox()
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    completer = combo.completer()
    if completer is not None:
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        if match_contains:
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
    combo.addItems(items)
    return combo
