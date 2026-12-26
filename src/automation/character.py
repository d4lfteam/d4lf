from typing import TYPE_CHECKING, override

import cv2

from src.automation.inventory import Inventory, SlotGrid
from src.perception import SearchArgs, SearchConfig, capture, crop, search
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    import numpy as np

    from src.settings import Template


class CharInventory(Inventory):
    grid = SlotGrid.CHARACTER
    junk_template = "junk_inv"

    def __init__(self) -> None:
        self._icon: tuple[dict[str, Template], list[int], np.ndarray] | None = None
        self.menu_name = "Char_Inventory"
        self.is_open_search_args = SearchArgs(ref=["sort_icon", "sort_icon_hover"], threshold=0.8, roi="sort_icon")
        self.open_hotkey = get_settings().char.inventory
        self.delay = 1  # Needed as they added a "fade-in" for the items

    @override
    def is_open(self, img: np.ndarray | None = None) -> bool:
        ui = get_ui_coordinates()
        x, y, w, h = map(int, ui.roi.sort_icon)
        bounds = (x, y, w, h)
        panel = capture(region=bounds) if img is None else crop(img, bounds)
        if self._icon is not None:
            templates, region, previous = self._icon
            current = crop(panel, region)
            if (
                templates is ui.templates
                and current.shape == previous.shape
                and cv2.norm(current, previous, cv2.NORM_INF) == 0
            ):
                return True
        query = self.is_open_search_args
        result = search(query.ref, panel, SearchConfig(threshold=query.threshold))
        if result.success:
            region = result.matches[0].region
            self._icon = ui.templates, region, crop(panel, region).copy()
        return result.success
