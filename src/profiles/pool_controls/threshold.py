from typing import TYPE_CHECKING

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtGui import QDoubleValidator, QIntValidator
from PyQt6.QtWidgets import QLineEdit, QMessageBox, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.profiles.validation import MAX_PERCENT

if TYPE_CHECKING:
    from src.profiles import AffixFilterModel, AspectUniqueFilterModel

VALUE_MODE = "Value"
PERCENT_MODE = "Min %"


class ThresholdWidget(QWidget):
    def __init__(self, threshold: AffixFilterModel | AspectUniqueFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.threshold = threshold
        self.mode_combo = IgnoreScrollWheelComboBox()
        self.mode_combo.setFixedSize(100, self.mode_combo.sizeHint().height())
        self.mode_combo.addItems([VALUE_MODE, PERCENT_MODE])
        self.mode_combo.setCurrentText(PERCENT_MODE if threshold.min_percent else VALUE_MODE)
        self.value_edit = QLineEdit()
        self.value_edit.setFixedSize(100, self.value_edit.sizeHint().height())
        self.value_edit.textChanged.connect(self.update_value)
        self.mode_combo.currentTextChanged.connect(self._update_mode)
        self._update_mode()

    def _is_percent(self) -> bool:
        return self.mode_combo.currentText() == PERCENT_MODE

    def _update_mode(self) -> None:
        if self._is_percent():
            self.threshold.value = None
            self.value_edit.setPlaceholderText("Percent (0-100)")
            self.value_edit.setValidator(QIntValidator(0, MAX_PERCENT, self.value_edit))
        else:
            self.threshold.min_percent = 0
            self.value_edit.setPlaceholderText("Value (optional)")
            self.value_edit.setValidator(QDoubleValidator(self.value_edit))
        self._show_threshold()

    def _show_threshold(self) -> None:
        value = self.threshold.min_percent or None if self._is_percent() else self.threshold.value
        with QSignalBlocker(self.value_edit):
            self.value_edit.setText("" if value is None else str(value))

    def update_value(self, text: str) -> None:
        # Qt reports intermediate input such as "-" before it is a number.
        try:
            if not self._is_percent():
                self.threshold.value = float(text) if text else None
                return
            percent = int(text or 0)
        except ValueError:
            return
        if 0 <= percent <= MAX_PERCENT:
            self.threshold.min_percent = percent
        else:
            QMessageBox.warning(self, "Warning", "Min % must be between 0 and 100.")
            self._show_threshold()

    def convert_to_min_percent(self, percent: int) -> None:
        self.mode_combo.setCurrentText(PERCENT_MODE)
        self.value_edit.setText(str(percent))
