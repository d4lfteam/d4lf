from typing import TYPE_CHECKING

from src.game_data import GameCatalog
from src.profiles import (
    AffixFilterCountModel,
    AffixFilterModel,
    CharmFilterModel,
    DynamicCharmFilterModel,
    DynamicSealFilterModel,
    SealFilterModel,
)
from src.profiles.editor.dialogs import NewNameDialog
from src.profiles.editor.pickers import CheckboxListDialog

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QWidget


class CreateCharmOrSeal(NewNameDialog):
    """Dialog for creating a new named charm or seal filter."""

    def __init__(self, item_list: list[str], is_charm: bool = True, parent: QWidget | None = None) -> None:
        label = "Charm" if is_charm else "Seal"
        super().__init__(
            f"Create {label}", f"{label} Name:", item_list, ("Name cannot be empty", "Name already exists"), parent
        )
        self.is_charm = is_charm

    def get_value(self) -> DynamicCharmFilterModel | DynamicSealFilterModel:
        item_name = self.name_input.text()
        affix_dict = GameCatalog().charm_affix_dict if self.is_charm else GameCatalog().seal_affix_dict
        default_affix = AffixFilterModel(name=next(iter(affix_dict.keys()), ""))
        default_pool = AffixFilterCountModel(count=[default_affix], min_count=1, max_count=3)
        if self.is_charm:
            return DynamicCharmFilterModel(root={item_name: CharmFilterModel(affix_pool=[default_pool])})
        return DynamicSealFilterModel(root={item_name: SealFilterModel(affix_pool=[default_pool])})


class SetPicker(CheckboxListDialog[str]):
    """Multi-select dialog for charm set names."""

    def __init__(self, parent: QWidget, selected_sets: list[str]) -> None:
        super().__init__(
            parent,
            window_title="Select Sets",
            groups={"Sets": sorted(GameCatalog().set_list)},
            selected=selected_sets,
            note_text="Select which sets this charm filter should match.",
        )

    def get_selected_sets(self) -> list[str]:
        return self.get_selected()
