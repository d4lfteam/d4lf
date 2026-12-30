from typing import override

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

from src.profiles.editor.helpers import IgnoreScrollWheelSpinBox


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
    def __init__(self, kind: str, existing_names: list[str], messages: tuple[str, str], parent: QWidget) -> None:
        super().__init__(f"Create {kind}", f"{kind} Name:", QLineEdit(), parent)
        self.existing_names = existing_names
        self.empty_message, self.duplicate_message = messages

    @override
    def accept(self) -> None:
        name = self.name_input.text()
        if not name or name in self.existing_names:
            QMessageBox.warning(self, "Warning", self.duplicate_message if name else self.empty_message)
            return
        super().accept()


def ask_number(parent: QWidget, name: str, maximum: int, default: int = 0) -> int | None:
    dialog = NameDialog(f"Set {name}", f"{name}:", IgnoreScrollWheelSpinBox(maximum, default), parent, width=250)
    return dialog.name_input.value() if dialog.exec() == QDialog.DialogCode.Accepted else None
