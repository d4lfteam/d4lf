from abc import abstractmethod
from typing import TYPE_CHECKING, override

from pydantic import RootModel
from PyQt6.QtWidgets import QDialog, QMessageBox, QPushButton, QWidget

from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.editor import NewNameDialog, TabGroupWidget, ask_number
from src.profiles.pool_controls.group_editor import GroupEditor
from src.profiles.validation import MAX_GREATER_AFFIX_COUNT, MAX_PERCENT

if TYPE_CHECKING:
    from collections.abc import Callable


class FilterTabGroup[ConfigT: ItemFilterModel | CharmFilterModel | SealFilterModel](
    TabGroupWidget[RootModel[dict[str, ConfigT]]]
):
    name_messages = ("Name cannot be empty", "Name already exists")

    def __init__(
        self,
        models: list[RootModel[dict[str, ConfigT]]],
        kind: str,
        model_type: type[RootModel[dict[str, ConfigT]]],
        editor_type: Callable[[RootModel[dict[str, ConfigT]]], GroupEditor[ConfigT]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(models, kind, parent)
        self._model_type = model_type
        self._editor_type = editor_type

    @override
    def prepare_models(self) -> str | None:
        configs: dict[str, ConfigT] = {}
        for group in self.models:
            for item_name, config in group.root.items():
                if item_name in configs:
                    QMessageBox.warning(
                        self,
                        "Warning",
                        f"{self.kind} name already exists, please rename {item_name} in the profile file.",
                    )
                    continue
                configs[item_name] = config
        self.models[:] = [self._model_type(root={name: config}) for name, config in configs.items()]
        return None

    @override
    def create_editor(self, model: RootModel[dict[str, ConfigT]]) -> QWidget:
        return self._editor_type(model)

    @override
    def tab_label(self, model: RootModel[dict[str, ConfigT]], index: int) -> str:
        return next(iter(model.root))

    @abstractmethod
    def default_config(self) -> ConfigT: ...

    @override
    def create_model(self) -> RootModel[dict[str, ConfigT]] | None:
        dialog = NewNameDialog(self.kind, self.tab_names(), self.name_messages, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return self._model_type(root={dialog.name_input.text(): self.default_config()})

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
        count = ask_number(self, "Min Greater Affix", MAX_GREATER_AFFIX_COUNT)
        if count is not None:
            for editor in self.editors():
                editor.greater_controls.set_min_greater(count)

    def convert_all_to_min_percent_of_affix(self) -> None:
        current_tab = self.tab_widget.currentWidget()
        if isinstance(current_tab, GroupEditor):
            percent = ask_number(self, "Min Percent Of Affix", MAX_PERCENT, default=70)
            if percent is not None:
                current_tab.affix_pools.convert_to_min_percent(percent)
