import logging
import time
from typing import TYPE_CHECKING

import cv2

from src.automation.inventory import Inventory, SlotGrid, named_region
from src.automation.mouse import Mouse
from src.automation.sort_button import has_sort_button
from src.automation.window import is_window_foreground
from src.perception import capture, crop, get_center, to_grid, window_to_monitor
from src.settings import get_settings

if TYPE_CHECKING:
    import numpy as np


LOGGER = logging.getLogger(__name__)
MIN_RED_SHARE = 0.30
MIN_RED_DIFFERENCE = 60
TAB_TIMEOUT = 1.5


def selected_tab(strip: np.ndarray, count: int) -> int | None:
    red = cv2.subtract(cv2.extractChannel(strip, 2), cv2.extractChannel(strip, 0))
    _, mask = cv2.threshold(red, MIN_RED_DIFFERENCE, 255, cv2.THRESH_BINARY)
    width, extra = divmod(mask.shape[1], count)
    active = []
    left = 0
    for i in range(count):
        right = left + width + (i < extra)
        section = mask[:, left:right]
        if cv2.countNonZero(section) > MIN_RED_SHARE * section.size:
            active.append(i)
        left = right
    return active[0] if len(active) == 1 else None


class Stash(Inventory):
    menu_name = "Stash"
    grid = SlotGrid.STASH
    sort_icon = "stash_sort_icon"

    def active_tab(self) -> int | None:
        tab_count = get_settings().general.max_stash_tabs
        x, y, w, h = named_region(f"tab_slots_{tab_count}")
        left, top, width, height = named_region(self.sort_icon)
        panel = capture(force_new=True, region=(left, y, x + w - left, top + height - y))
        # Firelight and the tabs of other menus can be just as red. Only the stash has a sort button here.
        if not has_sort_button(crop(panel, (0, top - y, width, height))):
            return None
        return selected_tab(crop(panel, (x - left, 0, w, h)), tab_count)

    def switch_to_tab(self, tab_idx: int) -> bool:
        if not is_window_foreground(self.window):
            return False
        active = self.active_tab()
        if active is None:
            return False
        if active == tab_idx:
            return True
        LOGGER.info(f"Switch Stash Tab to: {tab_idx}")
        tab_count = get_settings().general.max_stash_tabs
        tabs = to_grid(named_region(f"tab_slots_{tab_count}"), 1, tab_count)
        target = window_to_monitor(get_center(tabs[tab_idx]))
        Mouse.move_direct(*target)
        time.sleep(0.025)
        if not is_window_foreground(self.window) or not Mouse.at(*target):
            return False
        Mouse.click("left")
        deadline = time.monotonic() + TAB_TIMEOUT
        while time.monotonic() < deadline:
            time.sleep(0.015)
            if not is_window_foreground(self.window):
                return False
            if self.active_tab() == tab_idx:
                return True
        LOGGER.warning("Could not confirm stash tab %s", tab_idx)
        return False
