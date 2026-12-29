from abc import abstractmethod
from typing import TYPE_CHECKING, override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from src.game_data import GameCatalog
from src.profiles.editor import NameDialog, button_row, rarity_row, searchable_combo, take_selected_rows

if TYPE_CHECKING:
    from src.profiles import TributeFilterModel

ASPECT_UPGRADES_TABNAME = "Aspect Upgrades"
TRIBUTES_TABNAME = "Tributes"


class RuleListTab(QWidget):
    add_label: str
    description: str
    empty_selection_warning = "Select at least one rule to remove."

    def __init__(self, items: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.items = items
        self.list_widget = QListWidget()
        self.loaded = False

    def load(self) -> None:
        if not self.loaded:
            self.setup_ui()
            self.loaded = True

    def setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 20, 0, 20)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        label = QLabel(self.description)
        label.setWordWrap(True)
        main_layout.addWidget(label)
        main_layout.addLayout(button_row((self.add_label, self.add_rule), ("Remove Selected", self.remove_selected)))
        self.add_extra_controls(main_layout)

        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.addItems([self.to_display_text(item) for item in self.items])
        main_layout.addWidget(self.list_widget)

    def add_rule(self) -> None:
        item = self.ask_rule()
        if item is not None:
            self.items.append(item)
            self.list_widget.addItem(self.to_display_text(item))

    def remove_selected(self) -> None:
        rows = take_selected_rows(self.list_widget)
        if not rows:
            QMessageBox.warning(self, "Warning", self.empty_selection_warning)
        for row in rows:
            self.items.pop(row)

    @abstractmethod
    def ask_rule(self) -> str | None: ...

    def to_display_text(self, item: str) -> str:
        return item

    def add_extra_controls(self, layout: QVBoxLayout) -> None:
        pass


class AspectUpgradesTab(RuleListTab):
    add_label = "Add Aspect"
    description = (
        "Add any legendary aspects you'd like to have favorited if an upgrade is found. "
        "See the readme on AspectUpgrades for more information."
    )

    @override
    def ask_rule(self) -> str | None:
        aspects = [name for name in GameCatalog().aspect_list if name not in self.items]
        dialog = NameDialog(self.add_label, "Aspect:", searchable_combo(aspects, match_contains=True))
        return dialog.name_input.currentText() if dialog.exec() == QDialog.DialogCode.Accepted else None


class CreateTribute(NameDialog[QComboBox]):
    def __init__(self, tributes: list[str]) -> None:
        self.keys = {label: key for key, label in GameCatalog().tribute_dict.items()}
        super().__init__("Create Tribute", "Tribute:", searchable_combo(sorted(self.keys)))
        self.tributes = tributes

    @override
    def accept(self) -> None:
        tribute = self.get_value()
        if tribute is None:
            QMessageBox.warning(self, "Warning", "Select a valid tribute from the list.")
        elif tribute in self.tributes:
            QMessageBox.warning(self, "Warning", "Tribute already exist. You can modify the existing one.")
        else:
            super().accept()

    def get_value(self) -> str | None:
        return self.keys.get(self.name_input.currentText())


class TributesTab(RuleListTab):
    add_label = "Add Tribute"
    description = "Add tribute names and select rarities you want to keep. Leaving rarities empty keeps all rarities."
    empty_selection_warning = "Select at least one tribute rule to remove."

    def __init__(self, tributes: TributeFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(tributes.name, parent)
        self.tributes = tributes

    @override
    def add_extra_controls(self, layout: QVBoxLayout) -> None:
        self.rarity_row = rarity_row(self, self.tributes.rarities)
        rarity_form = QFormLayout()
        rarity_form.addRow("Rarities:", self.rarity_row)
        layout.addLayout(rarity_form)

    @override
    def ask_rule(self) -> str | None:
        dialog = CreateTribute(self.items)
        return dialog.get_value() if dialog.exec() == QDialog.DialogCode.Accepted else None

    @override
    def to_display_text(self, item: str) -> str:
        return f"Tribute: {GameCatalog().tribute_dict[item]}"
