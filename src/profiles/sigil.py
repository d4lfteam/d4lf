from functools import partial
from typing import TYPE_CHECKING, Literal, cast, override

from PyQt6.QtCore import QSettings, QSignalBlocker, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from src.desktop.widgets import IgnoreScrollWheelComboBox
from src.game_data import SIGIL_RULE_TARGET_TYPES, SigilRules, SigilRuleTarget, SigilRuleTargetType
from src.profiles import SigilConditionModel, SigilFilterModel, SigilPriority
from src.profiles.editor import (
    Container,
    button_row,
    ok_cancel_buttons,
    rarity_row,
    searchable_combo,
    select_to_delete,
    take_selected_rows,
)

if TYPE_CHECKING:
    from PyQt6.QtGui import QCloseEvent

SIGILS_TABNAME = "Sigils"
SigilList = Literal["whitelist", "blacklist"]


def _displays(kind: SigilRuleTargetType) -> list[str]:
    return [target.display for target in SigilRules.default().targets(kind)]


def _warn_duplicate(parent: QWidget, list_name: str) -> None:
    QMessageBox.warning(parent, "Warning", f"Sigil already exist in {list_name}. You can modify the existing one.")


def _rules(sigils: SigilFilterModel, list_name: SigilList) -> list[SigilConditionModel]:
    return sigils.whitelist if list_name == "whitelist" else sigils.blacklist


class CreateSigil(QDialog):
    def __init__(self, sigils: SigilFilterModel) -> None:
        super().__init__()
        self._sigils = sigils
        self.settings = QSettings("d4lf", "profile_editor")

        self.setWindowTitle("Create Sigil")
        self.setMinimumSize(420, 220)
        self.resize(self.settings.value("create_sigil_size", QSize(420, 220)))

        self.kind_input = IgnoreScrollWheelComboBox()
        self.kind_input.addItems(SIGIL_RULE_TARGET_TYPES)
        self.kind_input.currentTextChanged.connect(self._populate_names)
        self.name_input = searchable_combo()
        self._populate_names()
        self.type_input = searchable_combo(["whitelist", "blacklist"])

        form_layout = QFormLayout()
        form_layout.addRow("Kind:", self.kind_input)
        form_layout.addRow("Name:", self.name_input)
        form_layout.addRow("Type: ", self.type_input)
        main_layout = QVBoxLayout(self)
        main_layout.addLayout(form_layout)
        main_layout.addWidget(ok_cancel_buttons(self))

    @property
    def _kind(self) -> SigilRuleTargetType:
        return cast("SigilRuleTargetType", self.kind_input.currentText())

    def _populate_names(self) -> None:
        self.name_input.clear()
        self.name_input.addItems(_displays(self._kind))

    def target(self) -> SigilRuleTarget:
        return SigilRules.default().target(self.name_input.currentText(), target_type=self._kind, display=True)

    def list_name(self) -> SigilList | None:
        # The type field accepts free text, so it may name neither list.
        names: dict[str, SigilList] = {"whitelist": "whitelist", "blacklist": "blacklist"}
        return names.get(self.type_input.currentText())

    @override
    def accept(self) -> None:
        name, list_name = self.target().name, self.list_name()
        if list_name is not None and any(rule.name == name for rule in _rules(self._sigils, list_name)):
            _warn_duplicate(self, list_name)
            return
        super().accept()

    @override
    def closeEvent(self, a0: QCloseEvent | None) -> None:
        self.settings.setValue("create_sigil_size", self.size())
        super().closeEvent(a0)


# The container's ".QWidget" stylesheet paints plain widgets, which would cover the list's row colours.
class _ConditionRow(QWidget):
    pass


class SigilWidget(Container):
    renamed = pyqtSignal()

    def __init__(self, sigil: SigilConditionModel) -> None:
        target = SigilRules.default().target(sigil.name)
        super().__init__(target.display, color_background=True)
        self.sigil = sigil
        self.kind = target.target_type

        self.name_combo = searchable_combo(_displays(self.kind))
        self.name_combo.setCurrentText(target.display)
        self.name_combo.setMaximumWidth(150)
        self.name_combo.currentIndexChanged.connect(self._rename)
        form_layout = QFormLayout()
        form_layout.addRow(f"{self.kind.title()}:", self.name_combo)

        self.condition_list = QListWidget()
        self.condition_list.setMinimumHeight(50)
        self.condition_list.setAlternatingRowColors(True)
        for condition in sigil.condition:
            self._show_condition(condition)

        title_layout = QHBoxLayout()
        title_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        title_layout.addSpacing(100)
        title_layout.addWidget(QLabel("Condition"))

        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addLayout(form_layout)
        layout.addLayout(button_row(("Add Condition", self.add_condition), ("Remove Condition", self.remove_selected)))
        layout.addLayout(title_layout)
        layout.addWidget(self.condition_list)
        self.content_layout.addWidget(widget)

    def _show_condition(self, condition: str) -> None:
        item = QListWidgetItem()
        combo = searchable_combo(_displays("affix"))
        combo.setMaximumWidth(600)
        combo.setCurrentText(SigilRules.default().target(condition, target_type="affix").display)
        combo.currentIndexChanged.connect(lambda: self._replace_condition(item, combo.currentText()))
        widget = _ConditionRow()
        layout = QHBoxLayout(widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(combo)
        item.setSizeHint(widget.sizeHint())
        self.condition_list.addItem(item)
        self.condition_list.setItemWidget(item, widget)

    def _replace_condition(self, item: QListWidgetItem, display: str) -> None:
        condition = SigilRules.default().target(display, target_type="affix", display=True).name
        self.sigil.condition[self.condition_list.row(item)] = condition

    def add_condition(self) -> None:
        condition = SigilRules.default().targets("affix")[0].name
        self.sigil.condition.append(condition)
        self._show_condition(condition)

    def remove_selected(self) -> None:
        for row in take_selected_rows(self.condition_list):
            self.sigil.condition.pop(row)

    def _rename(self) -> None:
        self._previous_title = self.title
        self._apply_name()
        self.renamed.emit()

    def _apply_name(self) -> None:
        self.title = self.name_combo.currentText()
        self.sigil.name = SigilRules.default().target(self.title, target_type=self.kind, display=True).name

    def revert_rename(self) -> None:
        with QSignalBlocker(self.name_combo):
            self.name_combo.setCurrentText(self._previous_title)
        self._apply_name()


class SigilsTab(QWidget):
    def __init__(self, sigil_model: SigilFilterModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sigil_model = sigil_model
        self.loaded = False

    def load(self) -> None:
        if not self.loaded:
            self.setup_ui()
            self.loaded = True

    def setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 20, 0, 20)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        main_layout.addLayout(
            button_row(
                ("Add Sigil", self.create_sigil),
                ("Remove Whitelist Sigil", lambda: self.remove_sigil("whitelist")),
                ("Remove Blacklist Sigil", lambda: self.remove_sigil("blacklist")),
            )
        )

        self.priority_combobox = searchable_combo(SigilPriority._member_names_)
        self.priority_combobox.setCurrentText(self.sigil_model.priority)
        self.priority_combobox.setMaximumWidth(150)
        self.priority_combobox.currentIndexChanged.connect(self.update_priority)
        form = QFormLayout()
        form.addRow("Priority:", self.priority_combobox)
        form.addRow("Rarities:", rarity_row(self, self.sigil_model.rarities))
        main_layout.addLayout(form)

        self.containers: dict[SigilList, Container] = {
            "whitelist": Container("Whitelist"),
            "blacklist": Container("Blacklist"),
        }
        for list_name, container in self.containers.items():
            container.first_expansion.connect(partial(self._populate, list_name))
            main_layout.addWidget(container)

    def _populate(self, list_name: SigilList) -> None:
        for rule in _rules(self.sigil_model, list_name):
            self._add_widget(list_name, rule)

    def _add_widget(self, list_name: SigilList, rule: SigilConditionModel) -> None:
        widget = SigilWidget(rule)
        widget.renamed.connect(lambda: self._revert_duplicate(list_name, widget))
        self.containers[list_name].content_layout.addWidget(widget)

    def create_sigil(self) -> None:
        dialog = CreateSigil(self.sigil_model)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        list_name = dialog.list_name()
        if list_name is None:
            return
        rule = SigilConditionModel(name=dialog.target().name)
        _rules(self.sigil_model, list_name).append(rule)
        if self.containers[list_name].populated:
            self._add_widget(list_name, rule)

    def remove_sigil(self, list_name: SigilList) -> None:
        rules = _rules(self.sigil_model, list_name)
        kind = list_name.title()
        entries = [(SigilRules.default().target(rule.name).display, rule.name) for rule in rules]
        to_delete = select_to_delete(None, f"Delete {kind} Sigil", kind, "Select Sigils to delete:", entries)
        rules[:] = [rule for rule in rules if rule.name not in to_delete]
        for widget in self.containers[list_name].content_widget.findChildren(SigilWidget):
            if widget.sigil.name in to_delete:
                widget.setParent(None)

    def update_priority(self) -> None:
        self.sigil_model.priority = SigilPriority(self.priority_combobox.currentText())

    def _revert_duplicate(self, list_name: SigilList, widget: SigilWidget) -> None:
        if any(
            rule is not widget.sigil and rule.name == widget.sigil.name for rule in _rules(self.sigil_model, list_name)
        ):
            _warn_duplicate(self, list_name)
            widget.revert_rename()
