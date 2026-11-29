from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtGui import QDoubleValidator, QIntValidator
from PyQt6.QtWidgets import QLineEdit, QMessageBox, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox

if TYPE_CHECKING:
    from src.profiles import AffixFilterModel, AspectUniqueFilterModel

VALUE_MODE = "Value"
PERCENT_MODE = "Min %"
MAX_PERCENT = 100


class ThresholdWidget(QWidget):
    """Row widget base owning the Value / Min % mode combo and threshold input of an affix or aspect filter."""

    def __init__(self, threshold: AffixFilterModel | AspectUniqueFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)  # ty: ignore[invalid-argument-type]  # PyQt6 stub bug, see #912
        self.threshold = threshold
        self.mode_combo = IgnoreScrollWheelComboBox()
        self.mode_combo.setFixedSize(100, self.mode_combo.sizeHint().height())
        self.mode_combo.addItems([VALUE_MODE, PERCENT_MODE])
        self.mode_combo.setCurrentText(PERCENT_MODE if threshold.min_percent else VALUE_MODE)
        self.value_edit = QLineEdit()
        self.value_edit.setFixedSize(100, self.value_edit.sizeHint().height())
        self.value_edit.textChanged.connect(self.update_value)
        self.mode_combo.currentTextChanged.connect(self.update_mode)
        self.update_mode(self.mode_combo.currentText())

    def refresh_value_input(self) -> None:
        if self.mode_combo.currentText() == PERCENT_MODE:
            self.value_edit.setPlaceholderText("Percent (0-100)")
            self.value_edit.setValidator(QIntValidator(0, 100, self.value_edit))
            display_value = "" if self.threshold.min_percent == 0 else str(self.threshold.min_percent)
        else:
            self.value_edit.setPlaceholderText("Value (optional)")
            self.value_edit.setValidator(QDoubleValidator(self.value_edit))
            display_value = "" if self.threshold.value is None else str(self.threshold.value)

        with QSignalBlocker(self.value_edit):
            self.value_edit.setText(display_value)

    def update_mode(self, current_text: str | None = None) -> None:
        mode = current_text or self.mode_combo.currentText()
        if mode == PERCENT_MODE:
            self.threshold.value = None
        else:
            self.threshold.min_percent = 0
        self.refresh_value_input()

    def update_value(self, value: str) -> None:
        if self.mode_combo.currentText() == PERCENT_MODE:
            try:
                percent = int(value) if value else 0
            except ValueError:
                return
            if not 0 <= percent <= MAX_PERCENT:
                QMessageBox.warning(self, "Warning", "Min % must be between 0 and 100.")
                self.refresh_value_input()
                return
            self.threshold.min_percent = percent
            self.threshold.value = None
            return

        try:
            self.threshold.value = float(value) if value else None
        except ValueError:
            return
        self.threshold.min_percent = 0

    def set_min_percent(self, percent: int, convert_mode: bool = False) -> None:
        if convert_mode and self.mode_combo.currentText() != PERCENT_MODE:
            self.mode_combo.setCurrentText(PERCENT_MODE)
        if self.mode_combo.currentText() != PERCENT_MODE:
            return
        self.value_edit.setText(str(percent))
