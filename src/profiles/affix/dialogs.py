from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemType
from src.profiles import AffixFilterCountModel, AffixFilterModel, DynamicItemFilterModel, ItemFilterModel
from src.profiles.editor.dialogs import NewNameDialog

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QWidget


class CreateItem(NewNameDialog):
    def __init__(self, item_list: list[str], parent: QWidget | None = None) -> None:
        messages = ("Item name cannot be empty", "Item name already exist")
        super().__init__("Create Item", "Item Name:", item_list, messages, parent)

    def get_value(self) -> DynamicItemFilterModel:
        item = ItemFilterModel()
        item.item_type = [ItemType.Amulet]
        item.affix_pool = [
            AffixFilterCountModel(count=[AffixFilterModel(name=next(iter(GameCatalog().affix_dict), ""))], min_count=2)
        ]
        item.min_power = 100
        return DynamicItemFilterModel(root={self.name_input.text(): item})
