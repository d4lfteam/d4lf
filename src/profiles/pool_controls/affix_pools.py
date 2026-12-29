from typing import TYPE_CHECKING, cast

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from src.profiles import AffixFilterCountModel, AffixFilterModel
from src.profiles.editor import (
    Container,
    button_row,
    header_label,
    header_row,
    select_to_delete,
    take_selected_rows,
    threshold_input,
)
from src.profiles.pool_controls.affix_widget import AffixWidget, affix_names

if TYPE_CHECKING:
    from collections.abc import Iterator

    from src.profiles.pool_controls.affix_widget import FilterKind

MAX_COUNT = 99


def _default_affix(kind: FilterKind) -> AffixFilterModel:
    return AffixFilterModel(name=next(iter(affix_names(kind))))


def default_pool(kind: FilterKind) -> AffixFilterCountModel:
    return AffixFilterCountModel(count=[_default_affix(kind)], min_count=1, max_count=3)


class AffixPoolWidget(QWidget):
    greater_changed = pyqtSignal()

    def __init__(self, pool: AffixFilterCountModel, kind: FilterKind, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pool = pool
        self._kind = kind

        config_layout = QHBoxLayout()
        config_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        for title, field, spacing in (("Min Count:", "min_count", 150), ("Max Count:", "max_count", 0)):
            label = header_label(title)
            label.setMaximumWidth(100)
            config_layout.addWidget(label)
            config_layout.addWidget(threshold_input(pool, field, MAX_COUNT, width=100))
            config_layout.addSpacing(spacing)

        self.affix_list = QListWidget()
        self.affix_list.setMinimumHeight(200)
        self.affix_list.setAlternatingRowColors(True)
        for affix in pool.count:
            self._add_item(affix)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addLayout(config_layout)
        layout.addLayout(button_row(("Add Affix", self.add_affix), ("Remove Affix", self.remove_selected)))
        layout.addLayout(header_row((250, "Affixes"), (400, "Greater"), (70, "Mode"), (85, "Threshold")))
        layout.addWidget(self.affix_list)

    def affix_widgets(self) -> Iterator[AffixWidget]:
        for row in range(self.affix_list.count()):
            yield cast("AffixWidget", self.affix_list.itemWidget(self.affix_list.item(row)))

    def add_affix(self) -> None:
        affix = _default_affix(self._kind)
        self.pool.count.append(affix)
        self._add_item(affix)

    def remove_selected(self) -> None:
        for row in take_selected_rows(self.affix_list):
            del self.pool.count[row]

    def _add_item(self, affix: AffixFilterModel) -> None:
        item = QListWidgetItem()
        widget = AffixWidget(affix, self._kind, self)
        widget.greater_checkbox.toggled.connect(self.greater_changed)
        item.setSizeHint(widget.sizeHint())
        self.affix_list.addItem(item)
        self.affix_list.setItemWidget(item, widget)


class AffixPoolSection(Container):
    greater_changed = pyqtSignal()

    def __init__(self, title: str, pools: list[AffixFilterCountModel], kind: FilterKind) -> None:
        super().__init__(title)
        self._pools = pools
        self._kind: FilterKind = kind
        self._entries: list[tuple[Container, AffixPoolWidget]] = []
        self.first_expansion.connect(self._load_pools)

    def add_pool(self) -> None:
        self.expand()
        pool = default_pool(self._kind)
        self._pools.append(pool)
        self._add_item(pool)

    def remove_pools(self) -> None:
        self.expand()
        entries = [(container.title, i) for i, (container, _) in enumerate(self._entries)]
        selected = select_to_delete(None, f"Delete {self.title}", self.title, "Select items to delete:", entries)
        if not selected:
            return
        for index in reversed(selected):
            self._entries.pop(index)[0].setParent(None)
            self._pools.pop(index)
        for index, (container, _) in enumerate(self._entries):
            container.title = f"Count {index}"
        self.greater_changed.emit()

    def convert_to_min_percent(self, percent: int) -> None:
        was_visible = self.content_widget.isVisible()
        self.expand()
        if not was_visible:
            self.collapse()
        for _, pool_widget in self._entries:
            for affix_widget in pool_widget.affix_widgets():
                affix_widget.convert_to_min_percent(percent)

    def _load_pools(self) -> None:
        for pool in self._pools:
            self._add_item(pool)

    def _add_item(self, pool: AffixFilterCountModel) -> None:
        container = Container(f"Count {len(self._entries)}", color_background=True)
        pool_widget = AffixPoolWidget(pool, self._kind, self)
        pool_widget.greater_changed.connect(self.greater_changed)
        container.content_layout.addWidget(pool_widget)
        self.content_layout.addWidget(container)
        self._entries.append((container, pool_widget))
        QTimer.singleShot(50, container.expand)
