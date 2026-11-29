from typing import TYPE_CHECKING, override

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QDialog, QMessageBox, QWidget

from src.game_data import GameCatalog
from src.profiles import CharmFilterModel, DynamicCharmFilterModel, DynamicSealFilterModel, SealFilterModel
from src.profiles.charm_seal.dialogs import SetPicker
from src.profiles.editor.helpers import create_picker_row, create_readonly_line_edit
from src.profiles.pool_controls import GroupEditor

if TYPE_CHECKING:
    from pydantic import RootModel

    from src.profiles.pool_controls import GeneralRow


def _set_summary(sets: list[str]) -> str:
    if not sets:
        return "No sets selected"
    return ", ".join(sets)


class BaseGroupEditor[ConfigT: CharmFilterModel | SealFilterModel](GroupEditor[ConfigT]):
    """Shared base editor class for single-named filters (Charms and Seals)."""

    def __init__(
        self, dynamic_filter: RootModel[dict[str, ConfigT]], is_charm: bool, parent: QWidget | None = None
    ) -> None:
        type_prefix = "charm" if is_charm else "seal"
        catalog = GameCatalog()
        affix_dict = catalog.charm_affix_dict if is_charm else catalog.seal_affix_dict
        super().__init__(dynamic_filter, type_prefix, next(iter(affix_dict), ""), f"{type_prefix}_of", parent)
        QTimer.singleShot(100, self.affix_pools.expand)


class CharmGroupEditor(BaseGroupEditor[CharmFilterModel]):
    """Editor widget for a single named charm filter."""

    def __init__(self, dynamic_filter: DynamicCharmFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(dynamic_filter, is_charm=True, parent=parent)

    @override
    def general_rows(self) -> list[GeneralRow]:
        self.set_line_edit = create_readonly_line_edit()
        self.refresh_set_summary()
        rarities, greater = super().general_rows()
        return [rarities, ("Sets:", create_picker_row(self.set_line_edit, self.edit_sets)), greater]

    def edit_sets(self) -> None:
        if self.config.unique_aspect:
            QMessageBox.warning(self, "Warning", "Cannot select sets when unique aspects are defined.")
            return
        dialog = SetPicker(parent=self, selected_sets=self.config.set)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config.set = dialog.get_selected_sets()
            self.refresh_set_summary()

    def refresh_set_summary(self) -> None:
        self.set_line_edit.setText(_set_summary(self.config.set))


class SealGroupEditor(BaseGroupEditor[SealFilterModel]):
    """Editor widget for a single named seal filter."""

    def __init__(self, dynamic_filter: DynamicSealFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(dynamic_filter, is_charm=False, parent=parent)
