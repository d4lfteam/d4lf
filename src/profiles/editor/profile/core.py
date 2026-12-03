from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QTabWidget, QWidget

from src.profiles import TributeFilterModel
from src.profiles.affix import AFFIXES_TABNAME, AffixesTab
from src.profiles.aspect import ASPECT_UPGRADES_TABNAME, AspectUpgradesTab
from src.profiles.charm_seal import CHARMS_TABNAME, SEALS_TABNAME, CharmsTab, SealsTab
from src.profiles.sigil import SIGILS_TABNAME, SigilsTab
from src.profiles.tribute import TRIBUTES_TABNAME, TributesTab
from src.profiles.unique import UNIQUES_TABNAME, UniquesTab

if TYPE_CHECKING:
    from src.profiles import LoadedProfile, ProfileModel


class ProfileEditor(QTabWidget):
    def __init__(self, loaded_profile: LoadedProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.loaded_profile = loaded_profile
        self.profile_model = loaded_profile.profile
        self._tributes_absent = self.profile_model.tributes is None
        self.affixes_tab = AffixesTab(self.profile_model.affixes)
        self.charms_tab = CharmsTab(self.profile_model.charms)
        self.seals_tab = SealsTab(self.profile_model.seals)
        self.aspect_upgrades_tab = AspectUpgradesTab(self.profile_model.aspect_upgrades)
        self.sigils_tab = SigilsTab(self.profile_model.sigils)
        self.tributes_tab = TributesTab(self.profile_model.tributes or TributeFilterModel())
        self.uniques_tab = UniquesTab(self.profile_model.global_uniques)
        self.tabs_by_name = {
            AFFIXES_TABNAME: self.affixes_tab,
            CHARMS_TABNAME: self.charms_tab,
            SEALS_TABNAME: self.seals_tab,
            ASPECT_UPGRADES_TABNAME: self.aspect_upgrades_tab,
            SIGILS_TABNAME: self.sigils_tab,
            TRIBUTES_TABNAME: self.tributes_tab,
            UNIQUES_TABNAME: self.uniques_tab,
        }
        self.currentChanged.connect(self.tab_changed)
        for name, tab in self.tabs_by_name.items():
            self.addTab(tab, name)

        self.setDocumentMode(True)
        self.setMovable(False)
        self.setTabPosition(QTabWidget.TabPosition.North)
        self.setElideMode(Qt.TextElideMode.ElideRight)

    def tab_changed(self, index: int) -> None:
        tab = self.tabs_by_name.get(self.tabText(index))
        if tab is not None:
            tab.load()

    def get_current_model(self) -> ProfileModel:
        # A missing Tributes section keeps all tributes, an empty one keeps none, so only attach real rules.
        if self._tributes_absent:
            tributes = self.tributes_tab.tributes
            self.profile_model.tributes = tributes if tributes.name or tributes.rarities else None
        return self.profile_model

    def mark_saved(self) -> None:
        self._tributes_absent = self.profile_model.tributes is None
