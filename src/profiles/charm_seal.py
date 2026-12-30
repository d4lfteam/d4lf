from typing import TYPE_CHECKING, override

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox, QWidget

from src.game_data import GameCatalog
from src.profiles import CharmFilterModel, DynamicCharmFilterModel, DynamicSealFilterModel, SealFilterModel
from src.profiles.editor import FilterPicker, PickerRow
from src.profiles.pool_controls import FilterTabGroup, GroupEditor, default_pool

if TYPE_CHECKING:
    from src.profiles.pool_controls import GeneralRow

CHARMS_TABNAME = "Charms"
SEALS_TABNAME = "Seals"


class SetRow(PickerRow[str]):
    def __init__(self, config: CharmFilterModel, parent: QWidget) -> None:
        super().__init__(
            config.set,
            lambda sets: ", ".join(sets) or "No sets selected",
            lambda selected: FilterPicker(
                parent,
                "Select Sets",
                {"Sets": sorted(GameCatalog().set_list)},
                selected,
                "Select which sets this charm filter should match.",
            ),
        )
        self._config = config
        self._parent = parent

    @override
    def edit(self) -> None:
        if self._config.unique_aspect:
            QMessageBox.warning(self._parent, "Warning", "Cannot select sets when unique aspects are defined.")
        else:
            super().edit()


class CharmGroupEditor(GroupEditor[CharmFilterModel]):
    def __init__(self, dynamic_filter: DynamicCharmFilterModel) -> None:
        super().__init__(dynamic_filter, "charm")
        QTimer.singleShot(100, self.affix_pools.expand)

    @override
    def general_rows(self) -> list[GeneralRow]:
        self.set_row = SetRow(self.config, self)
        rarities, greater = super().general_rows()
        return [rarities, ("Sets:", self.set_row), greater]


class SealGroupEditor(GroupEditor[SealFilterModel]):
    def __init__(self, dynamic_filter: DynamicSealFilterModel) -> None:
        super().__init__(dynamic_filter, "seal")
        QTimer.singleShot(100, self.affix_pools.expand)


class CharmsTab(FilterTabGroup[CharmFilterModel]):
    def __init__(self, charms_model: list[DynamicCharmFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(charms_model, "Charm", DynamicCharmFilterModel, CharmGroupEditor, parent)

    @override
    def default_config(self) -> CharmFilterModel:
        return CharmFilterModel(affix_pool=[default_pool("charm")])


class SealsTab(FilterTabGroup[SealFilterModel]):
    def __init__(self, seals_model: list[DynamicSealFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(seals_model, "Seal", DynamicSealFilterModel, SealGroupEditor, parent)

    @override
    def default_config(self) -> SealFilterModel:
        return SealFilterModel(affix_pool=[default_pool("seal")])
