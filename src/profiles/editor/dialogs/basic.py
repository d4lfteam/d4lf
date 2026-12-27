from typing import TYPE_CHECKING, override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.game_data import MAX_POWER

if TYPE_CHECKING:
    from collections.abc import Callable

    from PyQt6.QtGui import QWheelEvent


class IgnoreScrollWheelSpinBox(QSpinBox):
    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    @override
    def wheelEvent(self, e: QWheelEvent | None) -> None:
        if self.hasFocus():
            super().wheelEvent(e)
        elif e is not None:
            e.ignore()


def threshold_input(maximum: int, value: int, on_change: Callable[[int], None]) -> IgnoreScrollWheelSpinBox:
    spin = IgnoreScrollWheelSpinBox()
    spin.setMaximum(maximum)
    spin.setValue(value)
    spin.setMaximumWidth(150)
    spin.valueChanged.connect(on_change)
    return spin


def ok_cancel_buttons(dialog: QDialog) -> QDialogButtonBox:
    button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    button_box.accepted.connect(dialog.accept)
    button_box.rejected.connect(dialog.reject)
    return button_box


class NameDialog[InputT: QLineEdit | QComboBox | QSpinBox](QDialog):
    def __init__(
        self, title: str, label: str, name_input: InputT, parent: QWidget | None = None, width: int = 300
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedSize(width, 150)
        self.name_input = name_input
        form = QFormLayout()
        form.addRow(QLabel(label), name_input)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(ok_cancel_buttons(self))


class NewNameDialog(NameDialog[QLineEdit]):
    def __init__(
        self,
        title: str,
        label: str,
        existing_names: list[str],
        messages: tuple[str, str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, label, QLineEdit(), parent)
        self.existing_names = existing_names
        self.empty_message, self.duplicate_message = messages

    @override
    def accept(self) -> None:
        name = self.name_input.text()
        if not name or name in self.existing_names:
            QMessageBox.warning(self, "Warning", self.duplicate_message if name else self.empty_message)
            return
        super().accept()


class _SpinDialog(NameDialog[IgnoreScrollWheelSpinBox]):
    title = ""
    label = ""
    minimum = 0
    maximum = 100
    default = 0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(self.title, self.label, IgnoreScrollWheelSpinBox(), parent, width=250)
        self.name_input.setRange(self.minimum, self.maximum)
        self.name_input.setValue(self.default)

    def get_value(self) -> int:
        return self.name_input.value()


class MinPowerDialog(_SpinDialog):
    title = "Set Min Power"
    label = "Min Power:"
    maximum = MAX_POWER
    default = MAX_POWER


class MinGreaterDialog(_SpinDialog):
    title = "Set Min Greater Affix"
    label = "Min Greater Affix:"
    maximum = 4


class MinPercentDialog(_SpinDialog):
    title = "Set Min Percent Of Affix"
    label = "Min Percent Of Affix:"
    default = 70
