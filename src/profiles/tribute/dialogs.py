from typing import override

from PyQt6.QtWidgets import QComboBox, QMessageBox, QWidget

from src.game_data import GameCatalog
from src.profiles import TributeFilterModel
from src.profiles.editor import searchable_combo
from src.profiles.editor.dialogs import NameDialog


class CreateTribute(NameDialog[QComboBox]):
    def __init__(self, tributes: list[str], parent: QWidget | None = None) -> None:
        super().__init__(
            "Create Tribute", "Tribute:", searchable_combo(sorted(GameCatalog().tribute_dict.values())), parent
        )
        self.tributes = tributes

    def _selected_tribute(self) -> str | None:
        reverse_dict = {v: k for k, v in GameCatalog().tribute_dict.items()}
        return reverse_dict.get(self.name_input.currentText())

    @override
    def accept(self) -> None:
        tribute_name = self._selected_tribute()
        if tribute_name is None:
            QMessageBox.warning(self, "Warning", "Select a valid tribute from the list.")
            return
        if tribute_name in self.tributes:
            QMessageBox.warning(self, "Warning", "Tribute already exist. You can modify the existing one.")
            return
        super().accept()

    def get_value(self) -> TributeFilterModel:
        tribute_name = self._selected_tribute()
        if tribute_name is None:
            msg = "Select a valid tribute from the list."
            raise ValueError(msg)
        return TributeFilterModel(name=[tribute_name], rarities=[])
