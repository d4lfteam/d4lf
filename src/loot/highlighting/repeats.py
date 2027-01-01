from typing import TYPE_CHECKING

import src.perception
from src.game_data import GameCatalog

if TYPE_CHECKING:
    from src.item import Item


class LastParse:
    def __init__(self) -> None:
        self._lines: list[str] | None = None
        self._catalog: dict[str, str] | None = None
        self._item: Item | None = None

    def parse(self, lines: list[str]) -> Item | None:
        catalog = GameCatalog().affix_dict
        if catalog is not self._catalog or lines != self._lines:
            item = src.perception.parse_item_text(lines)
            self._lines = lines.copy()
            self._catalog = catalog
            self._item = item
        return self._item
