from typing import TYPE_CHECKING, override

from pydantic import RootModel
from PyQt6.QtWidgets import QDialog, QMessageBox, QPushButton, QWidget

from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.editor.dialogs import MinGreaterDialog, MinPercentDialog
from src.profiles.editor.tabs import TabGroupWidget
from src.profiles.pool_controls.group_editor import GroupEditor

if TYPE_CHECKING:
    from collections.abc import Callable


class FilterTabGroup[ConfigT: ItemFilterModel | CharmFilterModel | SealFilterModel](
    TabGroupWidget[RootModel[dict[str, ConfigT]]]
):
    """One closable group-editor tab per named filter, with bulk Greater Affix and Min % actions."""

    def __init__(
        self,
        models: list[RootModel[dict[str, ConfigT]]],
        label: str,
        editor_type: Callable[[RootModel[dict[str, ConfigT]]], GroupEditor[ConfigT]],
        parent: QWidget | None = None,
    ) -> None:
        self.label = label
        self._editor_type = editor_type
        super().__init__(models, parent)

    @override
    def prepare_models(self) -> str | None:
        """Split multi-key models into single-key ones, dropping repeated names with a warning."""
        item_names: set[str] = set()
        normalized_models: list[RootModel[dict[str, ConfigT]]] = []
        for group in self.models:
            for item_name, config in group.root.items():
                if item_name in item_names:
                    QMessageBox.warning(
                        self,
                        "Warning",
                        f"{self.label} name already exists, please rename {item_name} in the profile file.",
                    )
                    continue
                item_names.add(item_name)
                normalized_models.append(type(group)(root={item_name: config}))
        self.models[:] = normalized_models
        return None

    @override
    def create_editor(self, model: RootModel[dict[str, ConfigT]]) -> QWidget:
        return self._editor_type(model)

    @override
    def tab_label(self, model: RootModel[dict[str, ConfigT]], index: int) -> str:
        return next(iter(model.root))

    @override
    def toolbar_name(self) -> str:
        return f"{self.label}sToolBar"

    @override
    def add_button_text(self) -> str:
        return f"Create {self.label}"

    @override
    def remove_button_text(self) -> str:
        return f"Remove {self.label}"

    @override
    def toolbar_buttons(self) -> list[QPushButton]:
        buttons = super().toolbar_buttons()
        for text, handler in (
            ("Set All Min GAs (Excludes Auto Synced Items)", self.set_all_min_greater_affix),
            ("Convert All To Min %", self.convert_all_to_min_percent_of_affix),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            buttons.append(button)
        return buttons

    def editors(self) -> list[GroupEditor[ConfigT]]:
        widgets = (self.tab_widget.widget(i) for i in range(self.tab_widget.count()))
        return [widget for widget in widgets if isinstance(widget, GroupEditor)]

    def set_all_min_greater_affix(self) -> None:
        dialog = MinGreaterDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for editor in self.editors():
                editor.greater_controls.set_min_greater(dialog.get_value())

    def convert_all_to_min_percent_of_affix(self) -> None:
        current_tab = self.tab_widget.currentWidget()
        if isinstance(current_tab, GroupEditor):
            dialog = MinPercentDialog(self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                current_tab.affix_pools.convert_to_min_percent(dialog.get_value())
