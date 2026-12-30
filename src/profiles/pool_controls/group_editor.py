from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFormLayout, QFrame, QLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.editor import PickerRow, button_row, rarity_row
from src.profiles.pool_controls.affix_pools import AffixPoolSection
from src.profiles.pool_controls.greater import GreaterAffixControls
from src.profiles.pool_controls.unique_aspects import UniqueAspectSection

if TYPE_CHECKING:
    from pydantic import RootModel

    from src.profiles.pool_controls.affix_widget import FilterKind

type GeneralRow = tuple[str, QWidget | QLayout]


class GroupEditor[ConfigT: ItemFilterModel | CharmFilterModel | SealFilterModel](QWidget):
    # Item filters additionally get an inherent pool; subclasses extend the general form via ``general_rows``.

    def __init__(self, dynamic_filter: RootModel[dict[str, ConfigT]], kind: FilterKind) -> None:
        super().__init__()
        self.item_name, self.config = next(iter(dynamic_filter.root.items()))
        self.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.MinimumExpanding)

        self.greater_controls = GreaterAffixControls(self.config, f"{kind}_{self.item_name}")
        general_form = QFormLayout()
        for label, field in self.general_rows():
            if isinstance(field, PickerRow):
                field.line_edit.setMinimumWidth(360)
            general_form.addRow(label, field)

        self.unique_aspects = UniqueAspectSection(self.config, kind)
        self.affix_pools = AffixPoolSection("Affix Pool", self.config.affix_pool, kind)
        pools = [self.affix_pools]
        if isinstance(self.config, ItemFilterModel):
            self.inherent_pools = AffixPoolSection("Inherent Pool", self.config.inherent_pool, kind)
            pools.append(self.inherent_pools)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        content_layout.addLayout(general_form)
        content_layout.addWidget(self.unique_aspects)
        for section in pools:
            section.greater_changed.connect(self.greater_controls.refresh)
            content_layout.addWidget(section)
        content_layout.addLayout(
            button_row(
                *((f"Add {section.title}", section.add_pool) for section in pools),
                *((f"Remove {section.title}", section.remove_pools) for section in pools),
            )
        )

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(content_widget)
        QVBoxLayout(self).addWidget(scroll_area)

    def general_rows(self) -> list[GeneralRow]:
        return [("Rarities:", rarity_row(self, self.config.rarities)), ("Min Greater Affixes:", self.greater_controls)]
