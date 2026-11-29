from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.game_data import ItemRarity
from src.profiles.editor.dialogs import ok_cancel_buttons

if TYPE_CHECKING:
    from collections.abc import Callable


def rarity_summary(rarities: list[ItemRarity]) -> str:
    if not rarities:
        return "All rarities"
    return ", ".join(r.value for r in rarities)


class CheckboxListDialog[OptionT](QDialog):
    """Generic multi-select checkbox dialog with one scrollable group box per option group.

    Subclasses (or callers) supply the option groups, current selection, and labels;
    this base handles checkbox creation, layout, clearing, and selection retrieval.
    """

    def __init__(
        self,
        parent: QWidget | None,
        window_title: str,
        groups: dict[str, list[OptionT]],
        selected: list[OptionT],
        note_text: str = "",
        option_text: Callable[[OptionT], str] = str,
        prompt: str = "",
        clearable: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.checkboxes: dict[OptionT, QCheckBox] = {}
        selected_set = set(selected)

        groups_layout = QHBoxLayout()
        for group_title, options in groups.items():
            group_box = QGroupBox(group_title)
            group_layout = QVBoxLayout(group_box)
            if prompt:
                group_layout.addWidget(QLabel(prompt))
            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            content_widget = QWidget()
            content_layout = QVBoxLayout(content_widget)
            content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            for option in options:
                checkbox = QCheckBox(option_text(option))
                checkbox.setChecked(option in selected_set)
                self.checkboxes[option] = checkbox
                content_layout.addWidget(checkbox)
            scroll_area.setWidget(content_widget)
            group_layout.addWidget(scroll_area)
            groups_layout.addWidget(group_box)

        layout = QVBoxLayout(self)
        layout.addLayout(groups_layout)
        if note_text:
            note_label = QLabel(note_text)
            note_label.setWordWrap(True)
            layout.addWidget(note_label)

        button_box = ok_cancel_buttons(self)
        clear_button = button_box.addButton("Clear", QDialogButtonBox.ButtonRole.ResetRole) if clearable else None
        if clear_button is not None:
            clear_button.clicked.connect(self.clear_selection)
        layout.addWidget(button_box)

    def clear_selection(self) -> None:
        for checkbox in self.checkboxes.values():
            checkbox.setChecked(False)

    def get_selected(self) -> list[OptionT]:
        return [option for option, checkbox in self.checkboxes.items() if checkbox.isChecked()]


class RarityPicker(CheckboxListDialog[ItemRarity]):
    def __init__(self, parent: QWidget, selected_rarities: list[ItemRarity]) -> None:
        super().__init__(
            parent,
            window_title="Select Rarities",
            groups={"Rarities": list(ItemRarity)},
            selected=selected_rarities,
            note_text="If no rarities are selected, all rarities will be kept for this filter.",
            option_text=lambda rarity: rarity.value,
        )

    def get_selected_rarities(self) -> list[ItemRarity]:
        return self.get_selected()


class SelectToDeleteDialog[ValueT](CheckboxListDialog[ValueT]):
    """Checkbox list with OK/Cancel that returns the values of the checked entries."""

    def __init__(
        self,
        title: str,
        group_title: str,
        prompt: str,
        entries: list[tuple[str, ValueT]],
        parent: QWidget | None = None,
    ) -> None:
        labels = {value: label for label, value in entries}
        super().__init__(
            parent,
            title,
            {group_title: list(labels)},
            [],
            option_text=labels.__getitem__,
            prompt=prompt,
            clearable=False,
        )
        self.setFixedSize(300, 300)

    def get_value(self) -> list[ValueT]:
        return self.get_selected()
