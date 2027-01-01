from typing import TYPE_CHECKING, ClassVar, Literal

from PyQt6 import sip
from PyQt6.QtCore import QSignalBlocker, QStringListModel, Qt
from PyQt6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QWidget

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.game_data import GameCatalog
from src.profiles.editor import refresh_widget_style, searchable_combo
from src.profiles.pool_controls.threshold import ThresholdWidget

if TYPE_CHECKING:
    from src.profiles import AffixFilterModel

FilterKind = Literal["affix", "charm", "seal"]
NO_SET = "(No Set Selected)"


def affix_names(kind: FilterKind) -> dict[str, str]:
    catalog = GameCatalog()
    return {"affix": catalog.affix_dict, "charm": catalog.charm_affix_dict, "seal": catalog.seal_affix_dict}[kind]


def _set_of(key: str, sets: set[str]) -> str | None:
    prefix, separator, _ = key.rpartition("_")
    while separator:
        if prefix in sets:
            return prefix
        prefix, separator, _ = prefix.rpartition("_")
    return None


class _SealChoices:
    def __init__(self, names: dict[str, str], set_list: list[str]) -> None:
        self.names = names
        self.set_list = set_list
        sets = set(set_list)
        self.options = [NO_SET, *sorted(sets)]
        self.groups: dict[str, dict[str, str]] = {option: {} for option in self.options}
        self.selection: dict[str, str] = {}
        for key, label in names.items():
            group = _set_of(key, sets) or NO_SET
            self.selection[key] = group
            prefix = f"{group.replace('_', ' ')} " if group != NO_SET else ""
            self.groups[group][key] = label.removeprefix(prefix)
        self.keys = {group: {label: key for key, label in entries.items()} for group, entries in self.groups.items()}
        self.labels = {group: sorted(keys) for group, keys in self.keys.items()}


class _Choices:
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names
        self.model = QStringListModel(sorted(names.values()), QApplication.instance())
        self.keys = {label: key for key, label in names.items()}


class AffixWidget(ThresholdWidget):
    _seals: ClassVar[_SealChoices | None] = None
    _choices: ClassVar[dict[FilterKind, _Choices]] = {}

    def __init__(self, affix: AffixFilterModel, kind: FilterKind = "affix", parent: QWidget | None = None) -> None:
        super().__init__(affix, parent)
        self.affix = affix
        self._names = affix_names(kind)
        self._keys: dict[str, str] = {}

        layout = QHBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setSpacing(50)

        self.name_combo = searchable_combo(match_contains=True)
        self.name_combo.setMaximumWidth(600)
        if kind == "seal":
            sets = GameCatalog().set_list
            choices = self._seals
            if choices is None or choices.names is not self._names or choices.set_list is not sets:
                choices = AffixWidget._seals = _SealChoices(self._names, sets)
            self._seal_choices = choices
            self.set_combo = IgnoreScrollWheelComboBox()
            self.set_combo.setFixedWidth(200)
            self.set_combo.addItems(choices.options)
            self.set_combo.setCurrentText(choices.selection.get(affix.name, NO_SET))
            self.set_combo.currentTextChanged.connect(self._show_set_affixes)
            layout.addWidget(self.set_combo)
            self._show_set_affixes(self.set_combo.currentText())
        else:
            self._show_shared_choices(kind)
        # currentIndexChanged misses some editable-combobox keyboard flows.
        self.name_combo.currentTextChanged.connect(self.update_name)

        self.greater_checkbox = QCheckBox("Greater")
        self.greater_checkbox.setChecked(affix.want_greater)
        self.greater_checkbox.setFixedWidth(80)
        self.greater_checkbox.setProperty("greaterCheckbox", True)  # ruff:ignore[FBT003]
        refresh_widget_style(self.greater_checkbox)
        self.greater_checkbox.toggled.connect(self._update_greater)

        layout.addWidget(self.name_combo)
        layout.addWidget(self.greater_checkbox)
        layout.addWidget(self.mode_combo)
        layout.addWidget(self.value_edit)

    def _show_set_affixes(self, selected_set: str) -> None:
        names = self._seal_choices.groups[selected_set]
        self._keys = self._seal_choices.keys[selected_set]
        with QSignalBlocker(self.name_combo):
            self.name_combo.clear()
            self.name_combo.addItems(self._seal_choices.labels[selected_set])
            if self.affix.name in names:
                self.name_combo.setCurrentText(names[self.affix.name])
            else:
                self.update_name(self.name_combo.currentText())

    def _show_shared_choices(self, kind: FilterKind) -> None:
        choices = self._choices.get(kind)
        if choices is None or choices.names is not self._names or sip.isdeleted(choices.model):
            choices = self._choices[kind] = _Choices(self._names)
        self._keys = choices.keys
        self.name_combo.setModel(choices.model)
        if self.affix.name in self._names:
            self.name_combo.setCurrentText(self._names[self.affix.name])

    def update_name(self, text: str) -> None:
        self.affix.name = self._keys.get(text, "")

    def _update_greater(self, checked: bool) -> None:
        self.affix.want_greater = checked
