from collections import Counter
from typing import override

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QDialog, QMessageBox, QPushButton, QWidget

from src.profiles import DynamicItemFilterModel, ItemFilterModel
from src.profiles.affix.dialogs import CreateItem
from src.profiles.affix.group import AffixGroupEditor
from src.profiles.editor.dialogs import MinPowerDialog
from src.profiles.pool_controls import FilterTabGroup, GroupEditor

AFFIXES_TABNAME = "Affixes"


class _PendingGroup(QWidget):
    def __init__(self, model: DynamicItemFilterModel) -> None:
        super().__init__()
        self.model = model


class AffixesTab(FilterTabGroup[ItemFilterModel]):
    def __init__(self, affixes_model: list[DynamicItemFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(affixes_model, "Item", AffixGroupEditor, parent)

    @override
    def setup_ui(self) -> None:
        super().setup_ui()
        self.tab_widget.currentChanged.connect(self._open_group)

    @override
    def create_editor(self, model: DynamicItemFilterModel) -> QWidget:
        return AffixGroupEditor(model) if not self.tab_widget.count() else _PendingGroup(model)

    def _open_group(self, index: int) -> None:
        tabs = self.tab_widget
        page = tabs.widget(index)
        if isinstance(page, _PendingGroup):
            editor = AffixGroupEditor(page.model)
            with QSignalBlocker(tabs):
                current = tabs.currentIndex()
                label = tabs.tabText(index)
                tabs.removeTab(index)
                tabs.insertTab(index, editor, label)
                tabs.setCurrentIndex(current)
            page.deleteLater()

    @override
    def editors(self) -> list[GroupEditor[ItemFilterModel]]:
        for index in range(self.tab_widget.count()):
            self._open_group(index)
        return super().editors()

    @override
    def prepare_models(self) -> str | None:
        counts = Counter(name for group in self.models for name in group.root)
        duplicate_names = sorted(name for name, count in counts.items() if count > 1)
        if not duplicate_names:
            return super().prepare_models()
        message = (
            f"Duplicate item name(s): {', '.join(duplicate_names)}. Rename them in the profile file before editing. "
            "The Affixes editor is disabled and your profile data was left unchanged."
        )
        QMessageBox.warning(self, "Warning", message)
        return message

    @override
    def create_model(self) -> DynamicItemFilterModel | None:
        dialog = CreateItem(self.tab_names(), self)
        return dialog.get_value() if dialog.exec() == QDialog.DialogCode.Accepted else None

    @override
    def toolbar_buttons(self) -> list[QPushButton]:
        set_all_min_power_button = QPushButton("Set all minPower")
        set_all_min_power_button.clicked.connect(self.set_all_min_power)
        return [*super().toolbar_buttons(), set_all_min_power_button]

    def set_all_min_power(self) -> None:
        dialog = MinPowerDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for editor in self.editors():
                if isinstance(editor, AffixGroupEditor):
                    editor.min_power.setValue(dialog.get_value())
