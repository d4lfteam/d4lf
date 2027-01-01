import logging
import time
from typing import TYPE_CHECKING, override

import cv2

from src.automation.inventory import Inventory, SlotGrid, named_region
from src.perception import capture, crop, identical, run_until_condition
from src.settings import get_settings
from src.settings.hotkeys import send

if TYPE_CHECKING:
    import numpy as np

    from src.automation.inventory import ItemSlot
    from src.item import Item

LOGGER = logging.getLogger(__name__)
OPEN_TIMEOUT = 10
MIN_ARROW_BALANCE = 12
MIN_RED_EXCESS = 30


class CharInventory(Inventory):
    menu_name = "Char_Inventory"
    grid = SlotGrid.CHARACTER

    def __init__(self) -> None:
        super().__init__()
        self._icon: tuple[tuple[int, int, int, int], np.ndarray] | None = None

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
        bounds = named_region("sort_icon")
        panel = capture(region=bounds) if img is None else crop(img, bounds)
        if self._icon is not None:
            region, previous = self._icon
            if identical(crop(panel, region), previous):
                return True
        region = _find_sort_arrows(panel)
        if region is None:
            return False
        self._icon = region, crop(panel, region).copy()
        return True


def _find_sort_arrows(panel: np.ndarray) -> tuple[int, int, int, int] | None:
    _, mask = cv2.threshold(cv2.extractChannel(panel, 1), 95, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    up = []
    down = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (0.24 * len(panel) <= h <= 0.42 * len(panel) and 0.2 * h <= w <= 0.48 * h):
            continue
        arrow = mask[y : y + h, x : x + w]
        # The arrowhead fills more of its half than the shaft does.
        balance = cv2.mean(arrow[: h // 2])[0] - cv2.mean(arrow[-(h // 2) :])[0]
        if balance > MIN_ARROW_BALANCE:
            up.append((x, y, w, h))
        elif balance < -MIN_ARROW_BALANCE:
            down.append((x, y, w, h))
    for x, y, w, h in up:
        for right, top, width, height in down:
            if abs(y - top) > h * 0.15 or abs(h - height) > h * 0.2 or not w <= right - x <= h * 0.55:
                continue
            blue, _, red, _ = cv2.mean(panel[y : y + h, x : right + width])
            if red - blue > MIN_RED_EXCESS:
                return x, min(y, top), right + width - x, max(y + h, top + height) - min(y, top)
    return None
