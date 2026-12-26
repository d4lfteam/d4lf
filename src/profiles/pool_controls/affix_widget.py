from typing import ClassVar, Protocol, runtime_checkable

from PyQt6 import sip
from PyQt6.QtCore import QSignalBlocker, QStringListModel, Qt
from PyQt6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.game_data import GameCatalog
from src.profiles import AffixFilterModel, SealFilterModel
from src.profiles.editor import refresh_widget_style, searchable_combo
from src.profiles.pool_controls.helpers import (
    affix_dict_for_widget,
    get_affixes_for_set,
    get_set_and_base_for_key,
    parent_config,
)
from src.profiles.pool_controls.threshold import ThresholdWidget


@runtime_checkable
class GreaterCountParent(Protocol):
    def refresh_greater_count(self) -> None: ...


class _Choices:
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names
        self.model = QStringListModel(sorted(names.values()), QApplication.instance())
        self.keys = {label: key for key, label in names.items()}


class AffixWidget(ThresholdWidget):
    _choices: ClassVar[dict[bool, _Choices]] = {}

    def __init__(self, affix: AffixFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(affix, parent)
        self.affix = affix
        self.filtered_affixes: dict[str, str] = {}
        self.is_seal = isinstance(parent_config(self), SealFilterModel)
        self.setup_ui()

    def setup_ui(self) -> None:
        layout = QHBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setSpacing(50)

        if self.is_seal:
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
        self.set_combo.setCurrentText(curr_set or "(No Set Selected)")
        self.set_combo.currentTextChanged.connect(self.populate_affix_combo)

    def populate_affix_combo(self) -> None:
        _blocker = QSignalBlocker(self.name_combo)
        affix_dict = self.get_affix_dict()

        if self.is_seal:
            self.name_combo.clear()
            selected_set = self.set_combo.currentText()
            target_set = None if selected_set == "(No Set Selected)" else selected_set
            self.filtered_affixes = get_affixes_for_set(affix_dict, GameCatalog().set_list, target_set)
            self._keys = {label: key for key, label in self.filtered_affixes.items()}
            self.name_combo.addItems(sorted(self.filtered_affixes.values()))
            if self.affix.name in self.filtered_affixes:
                self.name_combo.setCurrentText(self.filtered_affixes[self.affix.name])
            else:
                self.update_name()
        else:
            charm = affix_dict is GameCatalog().charm_affix_dict
            choices = self._choices.get(charm)
            if choices is None or choices.names is not affix_dict or sip.isdeleted(choices.model):
                choices = self._choices[charm] = _Choices(affix_dict)
            self._keys = choices.keys
            self.name_combo.setModel(choices.model)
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
        self.greater_checkbox.setChecked(self.affix.want_greater)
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
        self.affix.name = self._keys.get(current_text or self.name_combo.currentText(), "")

    def update_greater(self) -> None:
        self.affix.want_greater = self.greater_checkbox.isChecked()
