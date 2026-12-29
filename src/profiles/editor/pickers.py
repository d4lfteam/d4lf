from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.game_data import ItemRarity
from src.profiles.editor.dialogs import ok_cancel_buttons

if TYPE_CHECKING:
    from collections.abc import Callable


class CheckboxListDialog[OptionT](QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        window_title: str,
        groups: dict[str, list[OptionT]],
        selected: list[OptionT],
        option_text: Callable[[OptionT], str] = str,
        prompt: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.checkboxes: dict[OptionT, QCheckBox] = {}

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
                checkbox.setChecked(option in selected)
                self.checkboxes[option] = checkbox
                content_layout.addWidget(checkbox)
            scroll_area.setWidget(content_widget)
            group_layout.addWidget(scroll_area)
            groups_layout.addWidget(group_box)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.addLayout(groups_layout)
        self.button_box = ok_cancel_buttons(self)
        self.main_layout.addWidget(self.button_box)

    def get_selected(self) -> list[OptionT]:
        return [option for option, checkbox in self.checkboxes.items() if checkbox.isChecked()]


class FilterPicker[OptionT](CheckboxListDialog[OptionT]):
    def __init__(
        self,
        parent: QWidget | None,
        window_title: str,
        groups: dict[str, list[OptionT]],
        selected: list[OptionT],
        note: str,
        option_text: Callable[[OptionT], str] = str,
    ) -> None:
        super().__init__(parent, window_title, groups, selected, option_text)
        note_label = QLabel(note)
        note_label.setWordWrap(True)
        self.main_layout.insertWidget(1, note_label)
        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(self.clear_selection)
        self.button_box.addButton(clear_button, QDialogButtonBox.ButtonRole.ResetRole)

    def clear_selection(self) -> None:
        for checkbox in self.checkboxes.values():
            checkbox.setChecked(False)


def select_to_delete[ValueT](
    parent: QWidget | None, title: str, group_title: str, prompt: str, entries: list[tuple[str, ValueT]]
) -> list[ValueT]:
    labels = {value: label for label, value in entries}
    dialog = CheckboxListDialog[ValueT](parent, title, {group_title: list(labels)}, [], labels.__getitem__, prompt)
    dialog.setFixedSize(300, 300)
    return dialog.get_selected() if dialog.exec() == QDialog.DialogCode.Accepted else []


class PickerRow[OptionT](QHBoxLayout):
    def __init__(
        self,
        selected: list[OptionT],
        summarize: Callable[[list[OptionT]], str],
        create_dialog: Callable[[list[OptionT]], CheckboxListDialog[OptionT]],
    ) -> None:
        super().__init__()
        self._selected = selected
        self._summarize = summarize
        self._create_dialog = create_dialog
        self.line_edit = QLineEdit(summarize(selected))
        self.line_edit.setReadOnly(True)
        self.addWidget(self.line_edit)
        edit_button = QPushButton("...")
        edit_button.setMaximumWidth(40)
        edit_button.clicked.connect(self.edit)
        self.addWidget(edit_button)
        self.addStretch()

    def edit(self) -> None:
        dialog = self._create_dialog(self._selected)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._selected[:] = dialog.get_selected()
            self.line_edit.setText(self._summarize(self._selected))


def rarity_row(parent: QWidget, rarities: list[ItemRarity]) -> PickerRow[ItemRarity]:
    return PickerRow(
        rarities,
        lambda selected: ", ".join(rarity.value for rarity in selected) or "All rarities",
        lambda selected: FilterPicker(
            parent,
            "Select Rarities",
            {"Rarities": list(ItemRarity)},
            selected,
            "If no rarities are selected, all rarities will be kept for this filter.",
            lambda rarity: rarity.value,
        ),
    )
