from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QWidget

from src.game_data import GameCatalog
from src.profiles import AspectUniqueFilterModel, CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.editor import Container, button_row, header_row, searchable_combo, take_selected_rows
from src.profiles.pool_controls.threshold import ThresholdWidget

if TYPE_CHECKING:
    from src.profiles.pool_controls.affix_widget import FilterKind


def _title(aspects: list[AspectUniqueFilterModel]) -> str:
    return f"Unique Aspects - {', '.join(aspect.name for aspect in aspects) or 'None'}"


class UniqueAspectWidget(ThresholdWidget):
    name_changed = pyqtSignal()

    def __init__(
        self, unique_aspect: AspectUniqueFilterModel, allowed_aspects: list[str], parent: QWidget | None = None
    ) -> None:
        super().__init__(unique_aspect, parent)
        self.unique_aspect = unique_aspect

        self.name_combo = searchable_combo(allowed_aspects, match_contains=True)
        self.name_combo.setMaximumWidth(600)
        self.name_combo.setCurrentText(unique_aspect.name)
        self.name_combo.currentTextChanged.connect(self._update_name)

        layout = QHBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setSpacing(50)
        layout.addWidget(self.name_combo)
        layout.addWidget(self.mode_combo)
        layout.addWidget(self.value_edit)
        self.setMinimumWidth(850)

    def _update_name(self, text: str) -> None:
        name = text.strip()
        if name in GameCatalog().aspect_unique_dict:
            self.unique_aspect.name = name
            self.name_changed.emit()


class UniqueAspectSection(Container):
    def __init__(self, config: ItemFilterModel | CharmFilterModel | SealFilterModel, kind: FilterKind) -> None:
        super().__init__(_title(config.unique_aspect))
        self._config = config
        prefix = "" if kind == "affix" else f"{kind}_of"
        self._allowed_aspects = sorted(name for name in GameCatalog().aspect_unique_dict if name.startswith(prefix))

        self.aspect_list = QListWidget()
        self.aspect_list.setFixedHeight(180)
        self.aspect_list.setAlternatingRowColors(True)
        self.aspect_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.aspect_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content_layout.addLayout(
            button_row(("Add Unique Aspect", self.add_aspect), ("Remove Unique Aspect", self.remove_selected_aspects))
        )
        self.content_layout.addLayout(header_row((25, "Aspect"), (440, "Mode"), (85, "Threshold")))
        self.content_layout.addWidget(self.aspect_list)

        self.first_expansion.connect(self._load_aspects)

    def add_aspect(self) -> None:
        if isinstance(self._config, CharmFilterModel) and self._config.set:
            QMessageBox.warning(self, "Warning", "Cannot add unique aspects when sets are selected.")
            return
        self.expand()
        existing_names = {unique_aspect.name for unique_aspect in self._config.unique_aspect}
        aspect_name = next((name for name in self._allowed_aspects if name not in existing_names), None)
        if aspect_name is None:
            QMessageBox.information(self, "Info", "All unique aspects have already been added.")
            return
        unique_aspect = AspectUniqueFilterModel(name=aspect_name)
        self._config.unique_aspect.append(unique_aspect)
        self._add_item(unique_aspect)
        self._refresh_title()

    def remove_selected_aspects(self) -> None:
        for row in take_selected_rows(self.aspect_list):
            del self._config.unique_aspect[row]
        self._refresh_title()

    def _refresh_title(self) -> None:
        self.title = _title(self._config.unique_aspect)

    def _load_aspects(self) -> None:
        for unique_aspect in self._config.unique_aspect:
            self._add_item(unique_aspect)

    def _add_item(self, unique_aspect: AspectUniqueFilterModel) -> None:
        item = QListWidgetItem()
        widget = UniqueAspectWidget(unique_aspect, self._allowed_aspects)
        widget.name_changed.connect(self._refresh_title)
        item_size = widget.sizeHint()
        item_size.setWidth(850)
        item.setSizeHint(item_size)
        self.aspect_list.addItem(item)
        self.aspect_list.setItemWidget(item, widget)
