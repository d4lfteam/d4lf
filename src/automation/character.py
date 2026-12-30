import logging
import time
from typing import TYPE_CHECKING, override

import cv2

from src.automation.inventory import Inventory, SlotGrid, named_region
from src.perception import SearchConfig, capture, crop, run_until_condition, search
from src.settings import get_settings, get_ui_coordinates
from src.settings.hotkeys import send

if TYPE_CHECKING:
    import numpy as np

    from src.automation.inventory import ItemSlot
    from src.item import Item
    from src.settings import Template

LOGGER = logging.getLogger(__name__)
OPEN_TIMEOUT = 10


class CharInventory(Inventory):
    menu_name = "Char_Inventory"
    grid = SlotGrid.CHARACTER
    junk_template = "junk_inv"

    def __init__(self) -> None:
        super().__init__()
        self._icon: tuple[dict[str, Template], list[int], np.ndarray] | None = None

    def open(self) -> bool:
        if self.is_open():
            LOGGER.debug(f"{self.menu_name} already open")
            return True
        hotkey = get_settings().char.inventory
        LOGGER.debug(f"Opening {self.menu_name} using hotkey {hotkey}")
        self.require_foreground()
        send(hotkey)
        _, success = run_until_condition(self.is_open, bool, OPEN_TIMEOUT)
        if not success:
            LOGGER.warning(f"Could not find {self.menu_name} after {OPEN_TIMEOUT} seconds")
        time.sleep(1)  # Items fade in after the menu opens.
        return success

    @override
    def read_slot(self, slot: ItemSlot) -> Item | None:
        try:
            return super().read_slot(slot)
        except InterruptedError:
            # The pointer is still on the item, so only its text is missing.
            self.require_slot(slot)
            LOGGER.warning("Skipping an item because its text could not be confirmed")
            return None

    def is_open(self, img: np.ndarray | None = None) -> bool:
        templates = get_ui_coordinates().templates
        bounds = named_region("sort_icon")
        panel = capture(region=bounds) if img is None else crop(img, bounds)
        if self._icon is not None:
            matched_templates, region, previous = self._icon
            current = crop(panel, region)
            if (
                matched_templates is templates
                and current.shape == previous.shape
                and cv2.norm(current, previous, cv2.NORM_INF) == 0
            ):
                return True
        result = search(("sort_icon", "sort_icon_hover"), panel, SearchConfig(threshold=0.8))
        if result.success:
            region = result.matches[0].region
            self._icon = templates, region, crop(panel, region).copy()
        return result.success
