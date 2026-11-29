from typing import Protocol, runtime_checkable

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.game_data import GameCatalog
from src.profiles import AffixFilterModel, SealFilterModel
from src.profiles.editor import refresh_widget_style, searchable_combo
from src.profiles.pool_controls.helpers import affix_dict_for_widget, get_affixes_for_set, get_set_and_base_for_key
from src.profiles.pool_controls.threshold import ThresholdWidget


@runtime_checkable
class GreaterCountParent(Protocol):
    def refresh_greater_count(self) -> None: ...


class AffixWidget(ThresholdWidget):
    def __init__(self, affix: AffixFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(affix, parent)
        self.affix = affix
        self.filtered_affixes: dict[str, str] = {}
        self.setup_ui()

    def get_parent_seal_config(self) -> SealFilterModel | None:
        curr = self
        while curr:
            config = getattr(curr, "config", None)
            if isinstance(config, SealFilterModel):
                return config
            curr = curr.parent()
        return None

    def setup_ui(self) -> None:
        layout = QHBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setSpacing(50)

        is_seal = self.get_parent_seal_config() is not None

        if is_seal:
            self.create_set_name_combobox()
            layout.addWidget(self.set_combo)

        self.create_affix_name_combobox()
        self.create_greater_checkbox()

        layout.addWidget(self.name_combo)
        layout.addWidget(self.greater_checkbox)
        layout.addWidget(self.mode_combo)
        layout.addWidget(self.value_edit)

        self.setLayout(layout)

    def get_affix_dict(self) -> dict[str, str]:
        return affix_dict_for_widget(self)

    def create_set_name_combobox(self) -> None:
        self.set_combo = IgnoreScrollWheelComboBox()
        self.set_combo.setFixedWidth(200)
        self.set_combo.addItems(["(No Set Selected)", *sorted(GameCatalog().set_list)])

        curr_set, _ = get_set_and_base_for_key(self.affix.name, GameCatalog().set_list)
        if curr_set is not None:
            self.set_combo.setCurrentText(curr_set)
        else:
            self.set_combo.setCurrentText("(No Set Selected)")

        self.set_combo.currentTextChanged.connect(self.on_set_changed)

    def on_set_changed(self) -> None:
        self.populate_affix_combo()
        if self.name_combo.count() > 0:
            self.name_combo.setCurrentIndex(0)
            self.update_name()

    def populate_affix_combo(self) -> None:
        _blocker = QSignalBlocker(self.name_combo)
        self.name_combo.clear()

        is_seal = self.get_parent_seal_config() is not None
        affix_dict = self.get_affix_dict()

        if is_seal:
            selected_set = self.set_combo.currentText()
            target_set = None if selected_set == "(No Set Selected)" else selected_set

            self.filtered_affixes = get_affixes_for_set(affix_dict, GameCatalog().set_list, target_set)
            self.name_combo.addItems(sorted(self.filtered_affixes.values()))

            curr_set, _ = get_set_and_base_for_key(self.affix.name, GameCatalog().set_list)
            if curr_set == target_set and self.affix.name in self.filtered_affixes:
                self.name_combo.setCurrentText(self.filtered_affixes[self.affix.name])
            else:
                if self.filtered_affixes:
                    first_text = min(self.filtered_affixes.values())
                    self.name_combo.setCurrentText(first_text)
                else:
                    self.name_combo.setCurrentText("")
                reverse_dict = {v: k for k, v in self.filtered_affixes.items()}
                self.affix.name = reverse_dict.get(self.name_combo.currentText(), "")
        else:
            self.name_combo.addItems(sorted(affix_dict.values()))
            if self.affix.name in affix_dict:
                self.name_combo.setCurrentText(affix_dict[self.affix.name])

    def create_affix_name_combobox(self) -> None:
        self.name_combo = searchable_combo(match_contains=True)
        self.name_combo.setMaximumWidth(600)
        self.populate_affix_combo()
        # currentIndexChanged misses some editable-combobox keyboard flows.
        self.name_combo.currentTextChanged.connect(self.update_name)

    def create_greater_checkbox(self) -> None:
        self.greater_checkbox = QCheckBox("Greater")
        self.greater_checkbox.setChecked(getattr(self.affix, "want_greater", False))
        self.greater_checkbox.setFixedWidth(80)
        self.greater_checkbox.setProperty("greaterCheckbox", True)  # ruff:ignore[FBT003]
        refresh_widget_style(self.greater_checkbox)
        self.greater_checkbox.stateChanged.connect(self.update_greater)
        self.greater_checkbox.stateChanged.connect(self.update_parent_count_label)

    def update_parent_count_label(self) -> None:
        parent = self.parent()
        while parent:
            if isinstance(parent, GreaterCountParent):
                parent.refresh_greater_count()
                break
            parent = parent.parent()

    def update_name(self, current_text: str | None = None) -> None:
        """Update the model only when the editable combobox contains a valid affix."""
        is_seal = self.get_parent_seal_config() is not None
        affix_dict = self.get_affix_dict()
        text = current_text or self.name_combo.currentText()

        if is_seal:
            reverse_dict = {v: k for k, v in self.filtered_affixes.items()}
            self.affix.name = reverse_dict.get(text, "")
        else:
            reverse_dict = {v: k for k, v in affix_dict.items()}
            self.affix.name = reverse_dict.get(text, "")

    def update_greater(self) -> None:
        self.affix.want_greater = self.greater_checkbox.isChecked()
