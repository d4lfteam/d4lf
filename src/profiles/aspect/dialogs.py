from PyQt6.QtWidgets import QComboBox, QWidget

from src.game_data import GameCatalog
from src.profiles.editor import searchable_combo
from src.profiles.editor.dialogs import NameDialog


class AddAspectUpgrade(NameDialog[QComboBox]):
    def __init__(self, aspect_upgrades: list[str], parent: QWidget | None = None) -> None:
        aspects = [name for name in GameCatalog().aspect_list if name not in aspect_upgrades]
        super().__init__("Add Aspect", "Aspect:", searchable_combo(aspects, match_contains=True), parent)

    def get_value(self) -> str:
        return self.name_input.currentText()
