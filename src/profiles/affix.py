from collections import Counter
from typing import TYPE_CHECKING, override

from PyQt6.QtCore import QSettings, QSignalBlocker
from PyQt6.QtWidgets import QMessageBox, QPushButton, QWidget

from src.game_data import MAX_POWER, GameCatalog, ItemType, is_armor, is_jewelry, is_weapon
from src.profiles import AffixFilterCountModel, AffixFilterModel, DynamicItemFilterModel, ItemFilterModel
from src.profiles.editor import FilterPicker, PickerRow, ask_number, threshold_input
from src.profiles.pool_controls import FilterTabGroup, GreaterAffixControls, GroupEditor

if TYPE_CHECKING:
    from src.profiles.pool_controls import GeneralRow

AFFIXES_TABNAME = "Affixes"


def _item_type_summary(item_types: list[ItemType]) -> str:
    return ", ".join(map(GameCatalog().item_type_label, item_types)) or "All item types"


class ItemTypePicker(FilterPicker[ItemType]):
    def __init__(self, parent: QWidget | None, selected: list[ItemType]) -> None:
        super().__init__(
            parent,
            "Select Item Types",
            {
                "Weapons": [item for item in ItemType if is_weapon(item) or item == ItemType.Shield],
                "Non-weapons": [
                    item for item in ItemType if (is_armor(item) or is_jewelry(item)) and item != ItemType.Shield
                ],
            },
            selected,
            "If no item types are selected, all item types will be evaluated for this filter.",
            GameCatalog().item_type_label,
        )
        self.resize(650, 500)


class AffixGroupEditor(GroupEditor[ItemFilterModel]):
    def __init__(self, dynamic_filter: DynamicItemFilterModel) -> None:
        super().__init__(dynamic_filter, "affix")

    @override
    def general_rows(self) -> list[GeneralRow]:
        self.min_power = threshold_input(self.config, "min_power", MAX_POWER)
        rarities, greater = super().general_rows()
        item_types = PickerRow(
            self.config.item_type, _item_type_summary, lambda selected: ItemTypePicker(self, selected)
        )
        return [("Item Types:", item_types), rarities, ("Minimum Power:", self.min_power), greater]


class _PendingGroup(QWidget):
    def __init__(self, model: DynamicItemFilterModel) -> None:
        super().__init__()
        self.model = model


class AffixesTab(FilterTabGroup[ItemFilterModel]):
    name_messages = ("Item name cannot be empty", "Item name already exist")

    def __init__(self, affixes_model: list[DynamicItemFilterModel], parent: QWidget | None = None) -> None:
        super().__init__(affixes_model, "Item", DynamicItemFilterModel, AffixGroupEditor, parent)
        self._settings = QSettings("d4lf", "profile_editor")

    @override
    def setup_ui(self) -> None:
        super().setup_ui()
        self.tab_widget.currentChanged.connect(self._open_group)

    @override
    def create_editor(self, model: DynamicItemFilterModel) -> QWidget:
        return _PendingGroup(model) if self.tab_widget.count() else super().create_editor(model)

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
    def set_min_greater(self, page: QWidget | None, count: int) -> None:
        if isinstance(page, _PendingGroup):
            name, config = next(iter(page.model.root.items()))
            if not GreaterAffixControls.auto_sync_enabled(self._settings, f"affix_{name}"):
                config.min_greater_affix_count = count
        else:
            super().set_min_greater(page, count)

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
    def default_config(self) -> ItemFilterModel:
        default_affix = AffixFilterModel(name=next(iter(GameCatalog().affix_dict)))
        return ItemFilterModel(
            item_type=[ItemType.Amulet],
            affix_pool=[AffixFilterCountModel(count=[default_affix], min_count=2)],
            min_power=100,
        )

    @override
    def toolbar_buttons(self) -> list[QPushButton]:
        set_all_min_power_button = QPushButton("Set all minPower")
        set_all_min_power_button.clicked.connect(self.set_all_min_power)
        return [*super().toolbar_buttons(), set_all_min_power_button]

    def set_all_min_power(self) -> None:
        min_power = ask_number(self, "Min Power", MAX_POWER, default=MAX_POWER)
        if min_power is not None:
            for index in range(self.tab_widget.count()):
                page = self.tab_widget.widget(index)
                if isinstance(page, _PendingGroup):
                    next(iter(page.model.root.values())).min_power = min_power
                elif isinstance(page, AffixGroupEditor):
                    page.min_power.setValue(min_power)
