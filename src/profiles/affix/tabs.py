from typing import override

from PyQt6.QtWidgets import QDialog, QMessageBox, QPushButton, QWidget

from src.profiles import DynamicItemFilterModel, ItemFilterModel
from src.profiles.affix.dialogs import CreateItem
from src.profiles.affix.group import AffixGroupEditor
from src.profiles.editor.dialogs import MinPowerDialog
from src.profiles.pool_controls import FilterTabGroup

AFFIXES_TABNAME = "Affixes"


class AffixesTab(FilterTabGroup[ItemFilterModel]):
    def __init__(self, affixes_model: list[DynamicItemFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(affixes_model, "Item", AffixGroupEditor, parent)

    @override
    def prepare_models(self) -> str | None:
        """Lock the editor instead of dropping data when an item name appears more than once."""
        names = [item_name for group in self.models for item_name in group.root]
        duplicate_names = sorted({name for name in names if names.count(name) > 1})
        if not duplicate_names:
            return super().prepare_models()
        message = (
            f"Duplicate item name(s): {', '.join(duplicate_names)}. Rename them in the profile file before editing. "
            "The Affixes editor is disabled and your profile data was left unchanged."
        )
        QMessageBox.warning(self, "Warning", message)
        return message

    @override
    def create_model(self) -> DynamicItemFilterModel | None:
        dialog = CreateItem(self.tab_names(), self)
        return dialog.get_value() if dialog.exec() == QDialog.DialogCode.Accepted else None

    @override
    def toolbar_buttons(self) -> list[QPushButton]:
        set_all_min_power_button = QPushButton("Set all minPower")
        set_all_min_power_button.clicked.connect(self.set_all_min_power)
        return [*super().toolbar_buttons(), set_all_min_power_button]

    def set_all_min_power(self) -> None:
        dialog = MinPowerDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for editor in self.editors():
                if isinstance(editor, AffixGroupEditor):
                    editor.min_power.setValue(dialog.get_value())
                    editor.update_min_power()
