from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.editor.helpers import create_picker_row, create_readonly_line_edit
from src.profiles.editor.pickers import RarityPicker, rarity_summary
from src.profiles.pool_controls.affix_pools import AffixPoolSection
from src.profiles.pool_controls.greater import GreaterAffixControls
from src.profiles.pool_controls.unique_aspects import UniqueAspectSection

if TYPE_CHECKING:
    from pydantic import RootModel

type GeneralRow = tuple[str, QWidget | QLayout]


class GroupEditor[ConfigT: ItemFilterModel | CharmFilterModel | SealFilterModel](QWidget):
    """Scrollable editor for one named filter: general form, unique aspects, affix pools, and pool buttons.

    Item filters additionally get an inherent pool; subclasses extend the general form via ``general_rows``.
    """

    def __init__(
        self,
        dynamic_filter: RootModel[dict[str, ConfigT]],
        type_prefix: str,
        default_affix: str,
        aspect_prefix: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # ty: ignore[invalid-argument-type]  # PyQt6 stub bug, see #912
        if len(dynamic_filter.root) != 1:
            msg = "GroupEditor requires a single-key dynamic filter model."
            raise ValueError(msg)
        self.item_name, self.config = next(iter(dynamic_filter.root.items()))
        self.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.MinimumExpanding)

        self.rarity_line_edit = create_readonly_line_edit()
        self.refresh_rarity_summary()
        self.greater_controls = GreaterAffixControls(self.config, f"{type_prefix}_{self.item_name}")
        general_form = QFormLayout()
        for label, field in self.general_rows():
            general_form.addRow(label, field)

        self.unique_aspects = UniqueAspectSection(self.config, aspect_prefix=aspect_prefix)
        self.affix_pools = AffixPoolSection("Affix Pool", self.config.affix_pool, default_affix)
        self.affix_pools.pools_removed.connect(self.greater_controls.refresh)
        pools = [("Affix Pool", self.affix_pools)]
        if isinstance(self.config, ItemFilterModel):
            self.inherent_pools = AffixPoolSection(
                "Inherent Pool", self.config.inherent_pool, default_affix, inherent=True
            )
            pools.append(("Inherent Pool", self.inherent_pools))

        pool_btn_layout = QHBoxLayout()
        for title, section in pools:
            add_button = QPushButton(f"Add {title}")
            add_button.clicked.connect(section.add_pool)
            pool_btn_layout.addWidget(add_button)
        for title, section in pools:
            remove_button = QPushButton(f"Remove {title}")
            remove_button.clicked.connect(section.remove_pools)
            pool_btn_layout.addWidget(remove_button)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        content_layout.addLayout(general_form)
        content_layout.addWidget(self.unique_aspects)
        for _title, section in pools:
            content_layout.addWidget(section)
        content_layout.addLayout(pool_btn_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(content_widget)
        QVBoxLayout(self).addWidget(scroll_area)

    def general_rows(self) -> list[GeneralRow]:
        """Rows of the general form; subclasses insert their own fields around these defaults."""
        return [
            ("Rarities:", create_picker_row(self.rarity_line_edit, self.edit_rarities)),
            ("Min Greater Affixes:", self.greater_controls),
        ]

    def refresh_greater_count(self) -> None:
        """Called by child ``AffixWidget``s when a Greater checkbox changes."""
        self.greater_controls.refresh()

    def edit_rarities(self) -> None:
        dialog = RarityPicker(self, self.config.rarities)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config.rarities = dialog.get_selected_rarities()
            self.refresh_rarity_summary()

    def refresh_rarity_summary(self) -> None:
        self.rarity_line_edit.setText(rarity_summary(self.config.rarities))
