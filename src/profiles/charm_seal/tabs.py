from typing import override

from PyQt6.QtWidgets import QDialog, QWidget

from src.profiles import CharmFilterModel, DynamicCharmFilterModel, DynamicSealFilterModel, SealFilterModel
from src.profiles.charm_seal.dialogs import CreateCharmOrSeal
from src.profiles.charm_seal.group import CharmGroupEditor, SealGroupEditor
from src.profiles.pool_controls import FilterTabGroup

CHARMS_TABNAME = "Charms"
SEALS_TABNAME = "Seals"


class CharmsTab(FilterTabGroup[CharmFilterModel]):
    def __init__(self, charms_model: list[DynamicCharmFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(charms_model, "Charm", CharmGroupEditor, parent)

    @override
    def create_model(self) -> DynamicCharmFilterModel | None:
        dialog = CreateCharmOrSeal(self.tab_names(), is_charm=True, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return DynamicCharmFilterModel(
            root={dialog.name_input.text(): CharmFilterModel(affix_pool=[dialog.default_pool()])}
        )


class SealsTab(FilterTabGroup[SealFilterModel]):
    def __init__(self, seals_model: list[DynamicSealFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(seals_model, "Seal", SealGroupEditor, parent)

    @override
    def create_model(self) -> DynamicSealFilterModel | None:
        dialog = CreateCharmOrSeal(self.tab_names(), is_charm=False, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return DynamicSealFilterModel(
            root={dialog.name_input.text(): SealFilterModel(affix_pool=[dialog.default_pool()])}
        )
