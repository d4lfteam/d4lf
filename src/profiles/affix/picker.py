from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemType, is_weapon
from src.profiles.editor.pickers import CheckboxListDialog

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QWidget


class ItemTypePicker(CheckboxListDialog[ItemType]):
    def __init__(self, parent: QWidget | None, item_types: list[ItemType], selected_item_types: list[ItemType]) -> None:
        weapons = [item_type for item_type in item_types if is_weapon(item_type) or item_type == ItemType.Shield]
        super().__init__(
            parent,
            window_title="Select Item Types",
            groups={"Weapons": weapons, "Non-weapons": [t for t in item_types if t not in weapons]},
            selected=selected_item_types,
            note_text="If no item types are selected, all item types will be evaluated for this filter.",
            option_text=GameCatalog().item_type_label,
        )
        self.resize(650, 500)

    def get_selected_item_types(self) -> list[ItemType]:
        return self.get_selected()
