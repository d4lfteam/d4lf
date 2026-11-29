from typing import override

from PyQt6.QtWidgets import QComboBox, QCompleter, QDialog, QFormLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.game_data import GameCatalog
from src.profiles import TributeFilterModel
from src.profiles.editor.dialogs import ok_cancel_buttons


class CreateTribute(QDialog):
    def __init__(self, tributes: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.tributes = tributes

        self.setWindowTitle("Create Tribute")
        self.setFixedSize(300, 150)

        self.main_layout = QVBoxLayout()
        self.form_layout = QFormLayout()

        self.name_label = QLabel("Tribute:")
        self.name_input = IgnoreScrollWheelComboBox()
        self.name_input.setEditable(True)
        self.name_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        name_completer = self.name_input.completer()
        if name_completer is not None:
            name_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.name_input.addItems(sorted(GameCatalog().tribute_dict.values()))
        self.form_layout.addRow(self.name_label, self.name_input)

        self.main_layout.addLayout(self.form_layout)
        self.main_layout.addWidget(ok_cancel_buttons(self))

        self.setLayout(self.main_layout)

    @override
    def accept(self) -> None:
        reverse_dict = {v: k for k, v in GameCatalog().tribute_dict.items()}
        tribute_name = reverse_dict.get(self.name_input.currentText())
        if tribute_name is None:
            QMessageBox.warning(self, "Warning", "Select a valid tribute from the list.")
            return
        if tribute_name in self.tributes:
            QMessageBox.warning(self, "Warning", "Tribute already exist. You can modify the existing one.")
            return
        super().accept()

    def get_value(self) -> TributeFilterModel:
        reverse_dict = {v: k for k, v in GameCatalog().tribute_dict.items()}
        tribute_name = reverse_dict.get(self.name_input.currentText())
        if tribute_name is None:
            msg = "Select a valid tribute from the list."
            raise ValueError(msg)
        return TributeFilterModel(name=[tribute_name], rarities=[])
