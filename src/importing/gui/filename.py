from typing import TYPE_CHECKING

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout

from src.importing.contracts import DEFAULT_FILENAME_PARTS, FilenamePart
from src.importing.gui.constants import FILENAME_PART_LABELS

if TYPE_CHECKING:
    from collections.abc import Callable

    from PyQt6.QtCore import QSettings


class FilenameControls:
    def __init__(self, layout: QVBoxLayout, settings: QSettings, on_change: Callable[[], None]) -> None:
        self._settings = settings
        self._on_change = on_change
        row = QHBoxLayout()
        row.addWidget(QLabel("Custom file name:"))
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Leave blank for default filename")
        self.input_box.textChanged.connect(on_change)
        row.addWidget(self.input_box)
        parts_button = QPushButton("Default filename includes...")
        menu = QMenu(parts_button)
        self.part_actions = {part: QAction(FILENAME_PART_LABELS[part], menu) for part in DEFAULT_FILENAME_PARTS}
        for part, action in self.part_actions.items():
            action.setCheckable(True)
            action.setChecked(self._part_setting(part))
            action.toggled.connect(lambda checked, part=part: self._handle_part_toggled(part, checked))
            menu.addAction(action)
        parts_button.setMenu(menu)
        row.addWidget(parts_button)
        layout.addLayout(row)
        self.summary_label = QLabel()
        layout.addWidget(self.summary_label)
        self._update_summary()

    def selected_parts(self) -> tuple[FilenamePart, ...]:
        return tuple(part for part in DEFAULT_FILENAME_PARTS if self.part_actions[part].isChecked())

    def _part_setting(self, part: FilenamePart) -> bool:
        value = self._settings.value(f"filename_part_{part.value}", "true")
        return value is True or str(value).strip().casefold() == "true"

    def _handle_part_toggled(self, part: FilenamePart, checked: bool) -> None:
        self._settings.setValue(f"filename_part_{part.value}", checked)
        self._update_summary()
        self._on_change()

    def _update_summary(self) -> None:
        labels = [FILENAME_PART_LABELS[part] for part in self.selected_parts()]
        self.summary_label.setText(f"Default file name: {'_'.join(labels) + '.yaml' if labels else 'none'}")
