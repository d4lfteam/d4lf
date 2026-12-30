from functools import partial
from typing import TYPE_CHECKING, override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QCompleter, QHBoxLayout, QLabel, QListWidget, QPushButton, QSpinBox, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pydantic import BaseModel
    from PyQt6.QtGui import QWheelEvent


class IgnoreScrollWheelSpinBox(QSpinBox):
    def __init__(self, maximum: int, value: int) -> None:
        super().__init__()
        self.setMaximum(maximum)
        self.setValue(value)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    @override
    def wheelEvent(self, e: QWheelEvent | None) -> None:
        if self.hasFocus():
            super().wheelEvent(e)
        elif e is not None:
            e.ignore()


def threshold_input(model: BaseModel, field: str, maximum: int, width: int = 150) -> IgnoreScrollWheelSpinBox:
    # An unlimited maxCount exceeds the range Qt accepts.
    spin = IgnoreScrollWheelSpinBox(maximum, min(getattr(model, field), maximum))
    spin.setMaximumWidth(width)
    spin.valueChanged.connect(partial(setattr, model, field))
    return spin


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


def header_row(*columns: tuple[int, str]) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
    for spacing, title in columns:
        layout.addSpacing(spacing)
        layout.addWidget(header_label(title))
    return layout


def button_row(*buttons: tuple[str, Callable[[], None]]) -> QHBoxLayout:
    layout = QHBoxLayout()
    for text, handler in buttons:
        button = QPushButton(text)
        button.clicked.connect(handler)
        layout.addWidget(button)
    return layout


def take_selected_rows(list_widget: QListWidget) -> list[int]:
    rows = sorted((list_widget.row(item) for item in list_widget.selectedItems()), reverse=True)
    for row in rows:
        list_widget.takeItem(row)
    return rows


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
