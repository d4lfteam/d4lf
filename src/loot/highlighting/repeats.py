from typing import TYPE_CHECKING

from src.game_data import GameCatalog
from src.perception import parse_item_text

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
            item = parse_item_text(lines)
            self._lines = lines.copy()
            self._catalog = catalog
            self._item = item
        return self._item
