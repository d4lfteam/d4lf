from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget

from src.game_data import SigilRules
from src.profiles import SigilConditionModel, SigilFilterModel, SigilPriority
from src.profiles.editor import SelectToDeleteDialog, searchable_combo
from src.profiles.editor.container import Container
from src.profiles.editor.pickers import RarityPicker, rarity_summary
from src.profiles.sigil.dialogs import CreateSigil
from src.profiles.sigil.widgets import SigilWidget

SIGILS_TABNAME = "Sigils"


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
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 20, 0, 20)
        self.main_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.create_button_layout()
        self.create_form()
        self.create_containers()

    def create_button_layout(self) -> None:
        btn_layout = QHBoxLayout()

        add_sigil_btn = QPushButton("Add Sigil")
        add_sigil_btn.clicked.connect(self.create_sigil)

        remove_whitelist_sigil_btn = QPushButton("Remove Whitelist Sigil")
        remove_whitelist_sigil_btn.clicked.connect(lambda _checked: self.remove_sigil())

        remove_blacklist_sigil_btn = QPushButton("Remove Blacklist Sigil")
        remove_blacklist_sigil_btn.clicked.connect(lambda _checked: self.remove_sigil(blacklist=True))

        btn_layout.addWidget(add_sigil_btn)
        btn_layout.addWidget(remove_whitelist_sigil_btn)
        btn_layout.addWidget(remove_blacklist_sigil_btn)
        self.main_layout.addLayout(btn_layout)

    def create_form(self) -> None:
        self.general_form = QFormLayout()
        self.priority_combobox = searchable_combo(SigilPriority._member_names_)
        self.priority_combobox.setCurrentText(self.sigil_model.priority)
        self.priority_combobox.setMaximumWidth(150)
        self.priority_combobox.currentIndexChanged.connect(self.update_priority)
        self.general_form.addRow("Priority:", self.priority_combobox)

        self.rarity_line_edit = QLineEdit()
        self.rarity_line_edit.setReadOnly(True)
        self.refresh_rarity_summary()
        rarity_layout = QHBoxLayout()
        rarity_layout.addWidget(self.rarity_line_edit)
        edit_rarities_btn = QPushButton("...")
        edit_rarities_btn.setMaximumWidth(40)
        edit_rarities_btn.clicked.connect(self.edit_rarities)
        rarity_layout.addWidget(edit_rarities_btn)
        rarity_layout.addStretch()
        self.general_form.addRow("Rarities:", rarity_layout)

        self.main_layout.addLayout(self.general_form)

    def create_containers(self) -> None:
        self.blacklist_container = Container("Blacklist")
        self.blacklist_layout = QVBoxLayout(self.blacklist_container.content_widget)
        self.whitelist_container = Container("Whitelist")
        self.whitelist_layout = QVBoxLayout(self.whitelist_container.content_widget)
        self._populated: set[bool] = set()
        self.blacklist_container.first_expansion.connect(lambda: self._populate(whitelist=False))
        self.whitelist_container.first_expansion.connect(lambda: self._populate(whitelist=True))
        self.main_layout.addWidget(self.whitelist_container)
        self.main_layout.addWidget(self.blacklist_container)

    def _populate(self, whitelist: bool) -> None:
        self._populated.add(whitelist)
        for rule in self._rules(whitelist):
            target = SigilRules.default().target(rule.name)
            self._add_widget(SigilWidget(target.display, rule, whitelist, kind=target.target_type))

    def _rules(self, whitelist: bool) -> list[SigilConditionModel]:
        return self.sigil_model.whitelist if whitelist else self.sigil_model.blacklist

    def _names(self, whitelist: bool) -> list[str]:
        return [rule.name for rule in self._rules(whitelist)]

    def _add_widget(self, widget: SigilWidget) -> None:
        widget.dungeon_changed.connect(lambda: self.on_dungeon_changed(widget))
        (self.whitelist_layout if widget.whitelist else self.blacklist_layout).addWidget(widget)

    def create_sigil(self) -> None:
        dialog = CreateSigil(self._names(whitelist=True), self._names(whitelist=False))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        sigil_name, type_name, kind = dialog.get_value()
        if type_name not in ("whitelist", "blacklist"):
            return
        whitelist = type_name == "whitelist"
        target = SigilRules.default().target(sigil_name, target_type=kind, display=True)
        sigil_condition = SigilConditionModel(name=target.name, condition=[])
        if whitelist in self._populated:
            self._add_widget(SigilWidget(sigil_name, sigil_condition, whitelist, kind=kind))
        self._rules(whitelist).append(sigil_condition)

    def remove_sigil(self, blacklist: bool = False) -> None:
        layout = self.blacklist_layout if blacklist else self.whitelist_layout
        rules = self._rules(whitelist=not blacklist)
        kind = "Blacklist" if blacklist else "Whitelist"
        sigil_rules = SigilRules.default()
        dialog = SelectToDeleteDialog(
            f"Delete {kind} Sigil",
            kind,
            "Select Sigils to delete:",
            [(sigil_rules.target(rule.name).display, rule.name) for rule in rules],
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            to_delete = set(dialog.get_value())
            rules[:] = [rule for rule in rules if rule.name not in to_delete]
            for index in reversed(range(layout.count())):
                item = layout.itemAt(index)
                widget = item.widget() if item is not None else None
                if not isinstance(widget, SigilWidget) or widget.sigil.name not in to_delete:
                    continue
                layout.takeAt(index)
                widget.setParent(None)

    def update_priority(self) -> None:
        self.sigil_model.priority = SigilPriority(self.priority_combobox.currentText())

    def refresh_rarity_summary(self) -> None:
        self.rarity_line_edit.setText(rarity_summary(self.sigil_model.rarities))

    def edit_rarities(self) -> None:
        picker = RarityPicker(self, self.sigil_model.rarities)
        if picker.exec() == QDialog.DialogCode.Accepted:
            self.sigil_model.rarities = picker.get_selected()
            self.refresh_rarity_summary()

    def on_dungeon_changed(self, sigil_widget: SigilWidget) -> None:
        sigil = sigil_widget.sigil
        if any(rule is not sigil and rule.name == sigil.name for rule in self._rules(sigil_widget.whitelist)):
            list_name = "whitelist" if sigil_widget.whitelist else "blacklist"
            QMessageBox.warning(
                self, "Warning", f"Sigil already exist in {list_name}. You can modify the existing one."
            )
            sigil_widget.revert_sigil_dungeon()
