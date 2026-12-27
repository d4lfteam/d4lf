from typing import override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFormLayout, QFrame, QGroupBox, QLineEdit, QScrollArea, QToolButton, QVBoxLayout, QWidget

from src.game_data import MAX_POWER
from src.profiles import GlobalUniqueModel
from src.profiles.editor.dialogs import threshold_input
from src.profiles.editor.tabs import TabGroupWidget

UNIQUES_TABNAME = "GlobalUniques"


class UniqueWidget(QWidget):
    def __init__(self, unique_model: GlobalUniqueModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.unique_model = unique_model
        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        content_widget = QWidget()
        content = QVBoxLayout(content_widget)
        content.setAlignment(Qt.AlignmentFlag.AlignTop)
        group = QGroupBox("Global Unique Rule")
        form = QFormLayout(group)
        self.profile_alias = QLineEdit(unique_model.profile_alias)
        self.profile_alias.setMaximumWidth(300)
        self.profile_alias.textChanged.connect(self.update_profile_alias)
        self.min_power = threshold_input(MAX_POWER, unique_model.min_power, self.update_min_power)
        self.min_greater = threshold_input(4, unique_model.min_greater_affix_count, self.update_min_greater_affix)
        self.min_percent = threshold_input(100, unique_model.min_percent_of_aspect, self.update_min_percent)
        form.addRow("Profile Alias:", self.profile_alias)
        form.addRow("Minimum Power:", self.min_power)
        form.addRow("Min Greater Affixes:", self.min_greater)
        form.addRow("Min Percent of Aspect:", self.min_percent)
        content.addWidget(group)
        scroll_area.setWidget(content_widget)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area)

    def update_profile_alias(self, value: str) -> None:
        self.unique_model.profile_alias = value.strip()

    def update_min_power(self, value: int) -> None:
        self.unique_model.min_power = value

    def update_min_greater_affix(self, value: int) -> None:
        self.unique_model.min_greater_affix_count = value

    def update_min_percent(self, value: int) -> None:
        self.unique_model.min_percent_of_aspect = value


class UniquesTab(TabGroupWidget[GlobalUniqueModel]):
    toolbar_name = "MyToolBar"
    add_button_text = "Create Rule"
    remove_button_text = "Remove Rule"

    @override
    def corner_widget(self) -> QToolButton:
        add_button = QToolButton()
        add_button.setText("+")
        add_button.clicked.connect(self.add_item)
        return add_button

    @override
    def create_editor(self, model: GlobalUniqueModel) -> UniqueWidget:
        return UniqueWidget(model)

    @override
    def tab_label(self, model: GlobalUniqueModel, index: int) -> str:
        return f"Unique Rule {index}"

    @override
    def create_model(self) -> GlobalUniqueModel:
        return GlobalUniqueModel()

    @override
    def after_models_changed(self) -> None:
        for i in range(self.tab_widget.count()):
            self.tab_widget.setTabText(i, f"Unique Rule {i}")
