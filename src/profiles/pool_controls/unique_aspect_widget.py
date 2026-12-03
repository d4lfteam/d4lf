from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QWidget

from src.game_data import GameCatalog
from src.profiles.editor import searchable_combo
from src.profiles.pool_controls.threshold import ThresholdWidget

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.profiles import AspectUniqueFilterModel

UNIQUE_ASPECTS_TITLE = "Unique Aspects"


class UniqueAspectWidget(ThresholdWidget):
    def __init__(
        self,
        unique_aspect: AspectUniqueFilterModel,
        allowed_aspects: list[str],
        on_name_changed: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(unique_aspect, parent)
        self.unique_aspect = unique_aspect
        self.allowed_aspects = allowed_aspects
        self.on_name_changed = on_name_changed
        self.setup_ui()

    def setup_ui(self) -> None:
        layout = QHBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setSpacing(50)

        self.create_aspect_name_combobox()

        layout.addWidget(self.name_combo)
        layout.addWidget(self.mode_combo)
        layout.addWidget(self.value_edit)

        self.setMinimumWidth(850)
        self.setLayout(layout)

    def create_aspect_name_combobox(self) -> None:
        self.name_combo = searchable_combo(match_contains=True)
        self.name_combo.addItems(self.allowed_aspects)
        self.name_combo.setMaximumWidth(600)
        if self.unique_aspect.name in GameCatalog().aspect_unique_dict:
            self.name_combo.setCurrentText(self.unique_aspect.name)
        self.name_combo.currentTextChanged.connect(self.update_name)

    def update_name(self, current_text: str | None = None) -> None:
        aspect_name = current_text or self.name_combo.currentText()
        aspect_name = aspect_name.strip()
        if aspect_name not in GameCatalog().aspect_unique_dict:
            return
        self.unique_aspect.name = aspect_name
        self.on_name_changed()
