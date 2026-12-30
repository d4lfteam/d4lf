import logging
from typing import TYPE_CHECKING, cast

from PyQt6.QtCore import QSettings, QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from src.profiles import LoadedProfile, ProfileDocumentError, ProfileSession, ProfileValidationError, TributeFilterModel
from src.profiles.affix import AFFIXES_TABNAME, AffixesTab
from src.profiles.charm_seal import CHARMS_TABNAME, SEALS_TABNAME, CharmsTab, SealsTab
from src.profiles.rule_lists import ASPECT_UPGRADES_TABNAME, TRIBUTES_TABNAME, AspectUpgradesTab, TributesTab
from src.profiles.sigil import SIGILS_TABNAME, SigilsTab
from src.profiles.unique import UNIQUES_TABNAME, UniquesTab

if TYPE_CHECKING:
    from PyQt6.QtGui import QStandardItem, QStandardItemModel

    from src.profiles import ProfileModel

LOGGER = logging.getLogger(__name__)


class ProfileEditor(QTabWidget):
    def __init__(self, loaded_profile: LoadedProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.loaded_profile = loaded_profile
        profile = self.profile_model = loaded_profile.profile
        self._tributes_absent = profile.tributes is None
        self.tributes_tab = TributesTab(profile.tributes or TributeFilterModel())
        self.sections = (
            (AFFIXES_TABNAME, AffixesTab(profile.affixes)),
            (CHARMS_TABNAME, CharmsTab(profile.charms)),
            (SEALS_TABNAME, SealsTab(profile.seals)),
            (ASPECT_UPGRADES_TABNAME, AspectUpgradesTab(profile.aspect_upgrades)),
            (SIGILS_TABNAME, SigilsTab(profile.sigils)),
            (TRIBUTES_TABNAME, self.tributes_tab),
            (UNIQUES_TABNAME, UniquesTab(profile.global_uniques)),
        )
        self.currentChanged.connect(lambda index: self.sections[index][1].load())
        for name, tab in self.sections:
            self.addTab(tab, name)

        self.setDocumentMode(True)
        self.setMovable(False)
        self.setTabPosition(QTabWidget.TabPosition.North)
        self.setElideMode(Qt.TextElideMode.ElideRight)

    def get_current_model(self) -> ProfileModel:
        # A missing Tributes section keeps all tributes, an empty one keeps none, so only attach real rules.
        if self._tributes_absent:
            tributes = self.tributes_tab.tributes
            self.profile_model.tributes = tributes if tributes.name or tributes.rarities else None
        return self.profile_model

    def mark_saved(self) -> None:
        self._tributes_absent = self.profile_model.tributes is None


class ProfileTab(QWidget):
    def __init__(self, initial_profile_name: str | None = None) -> None:
        super().__init__()
        self.settings = QSettings("d4lf", "profile_editor")
        self.session = ProfileSession()
        self.model_editor: ProfileEditor | None = None

        self.profile_combo = QComboBox()
        self.profile_combo.currentIndexChanged.connect(self.profile_selection_changed)
        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_yaml)
        self.refresh_button = QPushButton("Undo Changes")
        self.refresh_button.clicked.connect(self.refresh)
        tools_groupbox = QGroupBox("Profile")
        tools_layout = QHBoxLayout(tools_groupbox)
        for control in (self.profile_combo, self.save_button, self.refresh_button):
            tools_layout.addWidget(control)
        info_layout = QHBoxLayout()
        info_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(tools_groupbox)

        scroll_area = QScrollArea(self)
        scroll_widget = QWidget(scroll_area)
        self.scrollable_layout = QVBoxLayout(scroll_widget)
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(scroll_widget)

        instructions_text = QTextBrowser()
        instructions_text.append(
            "Select a profile from the dropdown. Click 'Save' to save your changes. Click 'Undo Changes' to revert your changes."
        )
        instructions_text.setFixedHeight(50)

        main_layout = QVBoxLayout(self)
        main_layout.addLayout(info_layout)
        main_layout.addWidget(scroll_area)
        main_layout.addWidget(QLabel("Instructions"))
        main_layout.addWidget(instructions_text)
        self._populate_profiles(initial_profile_name)

    @property
    def current_profile_name(self) -> str:
        return "" if self.model_editor is None else self.model_editor.loaded_profile.path.stem

    def _add_disabled_item(self, label: str) -> None:
        self.profile_combo.addItem(label, None)
        model = cast("QStandardItemModel", self.profile_combo.model())
        cast("QStandardItem", model.item(self.profile_combo.count() - 1)).setEnabled(False)

    def _populate_profiles(self, initial_profile_name: str | None) -> None:
        catalog = self.session.discover()
        with QSignalBlocker(self.profile_combo):
            for label, names in (("Active", catalog.active), ("Inactive", catalog.inactive)):
                if names:
                    self._add_disabled_item(f"--------- {label} Profiles ---------")
                for name in names:
                    self.profile_combo.addItem(name, name)

        if not catalog.paths:
            self._add_disabled_item("No profiles found")
            for control in (self.profile_combo, self.save_button, self.refresh_button):
                control.setEnabled(False)
            return

        candidates = (initial_profile_name, self.settings.value("last_opened_profile"))
        fallback = (catalog.active or catalog.inactive)[0]
        self.load_selected_profile(next((name for name in candidates if name in catalog.paths), fallback))

    def profile_selection_changed(self, index: int) -> None:
        selected_profile = self.profile_combo.itemData(index)
        if selected_profile and selected_profile != self.current_profile_name:
            self.load_selected_profile(selected_profile)

    def load_selected_profile(self, profile_name: str) -> None:
        if self._load_profile(profile_name):
            LOGGER.info(f"Profile {profile_name.replace('_', ' ')} loaded into profile editor.")
        with QSignalBlocker(self.profile_combo):
            self.profile_combo.setCurrentIndex(self.profile_combo.findData(self.current_profile_name))

    def refresh(self) -> None:
        if self.current_profile_name and self._load_profile(self.current_profile_name):
            LOGGER.info(f"Profile {self.current_profile_name.replace('_', ' ')} refreshed.")

    def _load_profile(self, profile_name: str) -> bool:
        try:
            loaded_profile = self.session.load(profile_name)
        except ProfileValidationError as error:
            QMessageBox.critical(self, "Validation Error", str(error))
            return False
        except ProfileDocumentError as error:
            LOGGER.error(error)
            return False
        self.settings.setValue("last_opened_profile", profile_name)
        self._set_model_editor(loaded_profile)
        return True

    def _set_model_editor(self, loaded_profile: LoadedProfile) -> None:
        if self.model_editor is not None:
            self.scrollable_layout.removeWidget(self.model_editor)
            self.model_editor.deleteLater()
        self.model_editor = ProfileEditor(loaded_profile)
        self.scrollable_layout.addWidget(self.model_editor)

    def save_yaml(self) -> bool:
        if self.model_editor is None:
            return False
        loaded_profile = self.model_editor.loaded_profile
        model = self.model_editor.get_current_model()
        try:
            validated_model = self.session.revalidate(model)
            coerced = validated_model != model
            if coerced and not self._confirm_coerced_save():
                QMessageBox.information(self, "Info", "Profile not saved.")
                return False
            self.session.save(loaded_profile, validated_model)
        # An exception escaping a Qt slot aborts the app and would lose the unsaved edits.
        except Exception as error:
            LOGGER.exception("Failed to save profile")
            QMessageBox.critical(self, "Error", f"Failed to save profile: {error}")
            return False
        QMessageBox.information(self, "Info", f"Profile saved successfully to {loaded_profile.path.name}")
        if coerced:
            self._set_model_editor(LoadedProfile(path=loaded_profile.path, profile=validated_model))
        else:
            self.model_editor.mark_saved()
        return True

    def _confirm_coerced_save(self) -> bool:
        reply = QMessageBox.warning(
            self,
            "Warning",
            "The profile model might not be valid. Do you still want to save your changes ?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard,
        )
        return reply == QMessageBox.StandardButton.Save

    def check_close_save(self) -> bool:
        if self.model_editor is None or not self.session.is_dirty(self.model_editor.get_current_model()):
            return True
        reply = QMessageBox.warning(
            self,
            "Unsaved Changes",
            "You have unsaved changes. Do you want to save them before closing?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            return self.save_yaml()
        return reply != QMessageBox.StandardButton.Cancel
