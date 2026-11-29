from typing import TYPE_CHECKING, override

from PyQt6.QtWidgets import QDialog, QWidget

from src.game_data import MAX_POWER, GameCatalog, ItemType, is_armor, is_jewelry, is_weapon
from src.profiles import ItemFilterModel
from src.profiles.affix.helpers import _item_type_summary
from src.profiles.affix.picker import ItemTypePicker
from src.profiles.editor.dialogs import IgnoreScrollWheelSpinBox
from src.profiles.editor.helpers import create_picker_row, create_readonly_line_edit
from src.profiles.pool_controls import GroupEditor

if TYPE_CHECKING:
    from src.profiles import DynamicItemFilterModel
    from src.profiles.pool_controls import GeneralRow

EDITABLE_ITEM_TYPES = [item for item in ItemType if is_armor(item) or is_jewelry(item) or is_weapon(item)]


class AffixGroupEditor(GroupEditor[ItemFilterModel]):
    def __init__(self, dynamic_filter: DynamicItemFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(dynamic_filter, "affix", next(iter(GameCatalog().affix_dict), ""), parent=parent)

    @override
    def general_rows(self) -> list[GeneralRow]:
        self.item_type_line_edit = create_readonly_line_edit()
        self.refresh_item_type_summary()
        self.min_power = IgnoreScrollWheelSpinBox()
        self.min_power.setMaximum(MAX_POWER)
        self.min_power.setValue(self.config.min_power)
        self.min_power.setMaximumWidth(150)
        self.min_power.valueChanged.connect(self.update_min_power)
        rarities, greater = super().general_rows()
        return [
            ("Item Types:", create_picker_row(self.item_type_line_edit, self.edit_item_types)),
            rarities,
            ("Minimum Power:", self.min_power),
            greater,
        ]

    def refresh_item_type_summary(self) -> None:
        self.item_type_line_edit.setText(_item_type_summary(self.config.item_type))

    def edit_item_types(self) -> None:
        item_type_picker = ItemTypePicker(self, EDITABLE_ITEM_TYPES, self.config.item_type)
        if item_type_picker.exec() == QDialog.DialogCode.Accepted:
            self.config.item_type = item_type_picker.get_selected_item_types()
            self.refresh_item_type_summary()

    def update_min_power(self) -> None:
        self.config.min_power = self.min_power.value()
