from typing import override

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFormLayout, QFrame, QGroupBox, QLineEdit, QScrollArea, QToolButton, QVBoxLayout, QWidget

from src.game_data import MAX_POWER
from src.profiles import GlobalUniqueModel
from src.profiles.editor import TabGroupWidget, threshold_input
from src.profiles.validation import MAX_GREATER_AFFIX_COUNT, MAX_PERCENT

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
        self.min_power = threshold_input(unique_model, "min_power", MAX_POWER)
        self.min_greater = threshold_input(unique_model, "min_greater_affix_count", MAX_GREATER_AFFIX_COUNT)
        self.min_percent = threshold_input(unique_model, "min_percent_of_aspect", MAX_PERCENT)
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


class UniquesTab(TabGroupWidget[GlobalUniqueModel]):
    def __init__(self, models: list[GlobalUniqueModel], parent: QWidget | None = None) -> None:
        super().__init__(models, "Rule", parent)

    @override
    def setup_ui(self) -> None:
        super().setup_ui()
        add_button = QToolButton()
        add_button.setText("+")
        add_button.clicked.connect(self.add_item)
        self.tab_widget.setCornerWidget(add_button)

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
    def close_tab(self, index: int) -> None:
        super().close_tab(index)
        for i in range(self.tab_widget.count()):
            self.tab_widget.setTabText(i, f"Unique Rule {i}")
