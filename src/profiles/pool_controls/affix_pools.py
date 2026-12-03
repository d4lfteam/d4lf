from typing import TYPE_CHECKING, cast

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QDialog, QVBoxLayout

from src.profiles import AffixFilterCountModel, AffixFilterModel
from src.profiles.editor import SelectToDeleteDialog
from src.profiles.editor.container import Container
from src.profiles.pool_controls.pool_widget import AffixPoolWidget

if TYPE_CHECKING:
    from collections.abc import Iterator

    from src.profiles.pool_controls.affix_widget import AffixWidget


class AffixPoolSection(Container):
    pools_removed = pyqtSignal()  # ty: ignore[missing-argument]  # PyQt6 stub bug, see #912

    def __init__(
        self, title: str, pools: list[AffixFilterCountModel], default_affix: str, inherent: bool = False
    ) -> None:
        super().__init__(title)
        self._pools = pools
        self._default_affix = default_affix
        self._inherent = inherent
        self._layout = QVBoxLayout(self.content_widget)
        self._entries: list[tuple[Container, AffixPoolWidget]] = []
        self.first_expansion.connect(self._load_pools)

    def add_pool(self) -> None:
        self.expand()
        pool = AffixFilterCountModel(
            count=[AffixFilterModel(name=self._default_affix, value=None)], min_count=1, max_count=3
        )
        self._pools.append(pool)
        self._add_item(pool)

    def remove_pools(self) -> None:
        self.expand()
        kind = "Inherent Pool" if self._inherent else "Affix Pool"
        dialog = SelectToDeleteDialog(
            f"Delete {kind}",
            kind,
            "Select items to delete:",
            [(container.header.name, i) for i, (container, _) in enumerate(self._entries)],
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        for index in reversed(dialog.get_value()):
            self._entries.pop(index)[0].setParent(None)  # ty: ignore[invalid-argument-type]  # PyQt6 stub bug, see #912
            self._pools.pop(index)
        for index, (container, _) in enumerate(self._entries):
            container.header.set_name(f"Count {index}")
        self.pools_removed.emit()

    def convert_to_min_percent(self, percent: int) -> None:
        for affix_widget in self._affix_widgets():
            affix_widget.set_min_percent(percent, convert_mode=True)

    def _load_pools(self) -> None:
        for pool in self._pools:
            self._add_item(pool)

    def _add_item(self, pool: AffixFilterCountModel) -> None:
        container = Container(f"Count {len(self._entries)}", color_background=True)
        pool_widget = AffixPoolWidget(pool, self)
        QVBoxLayout(container.content_widget).addWidget(pool_widget)
        self._layout.addWidget(container)
        self._entries.append((container, pool_widget))
        QTimer.singleShot(50, container.expand)

    def _affix_widgets(self) -> Iterator[AffixWidget]:
        was_visible = self.content_widget.isVisible()
        self.expand()
        if not was_visible:
            self.collapse()
        for _, pool_widget in self._entries:
            affix_list = pool_widget.affix_list
            for row in range(affix_list.count()):
                yield cast("AffixWidget", affix_list.itemWidget(affix_list.item(row)))
