import logging
import time
from queue import Empty, Queue
from typing import TYPE_CHECKING, override

import cv2

from src.automation.inventory import Inventory, SlotGrid
from src.automation.mouse import Mouse
from src.automation.window import WindowSpec, is_window_foreground
from src.perception import (
    Publisher,
    SearchArgs,
    SearchConfig,
    abs_window_to_monitor,
    capture,
    crop,
    get_center,
    parse_item_text,
    search,
    to_grid,
    window_to_monitor,
)
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    import numpy as np

    from src.automation.inventory import ItemSlot
    from src.item import Item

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
    grid = SlotGrid.STASH
    junk_template = "junk_stash"

    def __init__(self) -> None:
        self.menu_name = "Stash"
        self.is_open_search_args = SearchArgs(
            ref=["stash_menu_icon", "stash_menu_icon_medium"], threshold=0.8, roi="stash_menu_icon", use_grayscale=True
        )
        self.window = WindowSpec(get_settings().advanced_options.process_name)
        self._header: tuple[str, tuple[int, int, int, int]] | None = None

    @override
    def is_open(self, img: np.ndarray | None = None) -> bool:
        x, y, w, h = map(int, get_ui_coordinates().roi.stash_menu_icon)
        bounds = (x, y, w, h)
        header = capture(force_new=True, region=bounds) if img is None else crop(img, bounds)
        return self._matches_header(header)

    def _matches_header(self, header: np.ndarray) -> bool:
        config = SearchConfig(threshold=self.is_open_search_args.threshold, use_grayscale=True)
        if self._header:
            name, area = self._header
            if search(name, crop(header, area), config).success:
                return True
        result = search(self.is_open_search_args.ref, header, config)
        if not result.success:
            return False
        match = result.matches[0]
        left, top, width, height = match.region
        self._header = match.name, (max(0, left - 4), max(0, top - 4), width + 8, height + 8)
        return True

    def active_tab(self) -> int | None:
        roi = get_ui_coordinates().roi
        x, y, w, h = map(int, roi.tab_slots)
        left, top, width, height = map(int, roi.stash_menu_icon)
        panel = capture(force_new=True, region=(x, top, w, y + h - top))
        if not self._matches_header(crop(panel, (left - x, 0, width, height))):
            return None
        strip = panel[-h:]
        return selected_tab(strip, get_settings().general.max_stash_tabs)

    def read_slot(self, slot: ItemSlot) -> Item | None:
        target = window_to_monitor(slot.center)
        first = self._hover_text(target)
        if first is None:
            return None
        # TTS carries no slot id. Require a second matching hover after leaving the grid.
        Mouse.move_direct(*abs_window_to_monitor((0, 0)))
        time.sleep(0.02)
        second = self._hover_text(target)
        if second != first or not self.at_slot(slot):
            raise InterruptedError
        return second

    def at_slot(self, slot: ItemSlot) -> bool:
        return is_window_foreground(self.window) and Mouse.at(*window_to_monitor(slot.center))

    def _hover_text(self, target: np.ndarray) -> Item | None:
        try:
            return self._wait_for_item(target, 0.12)
        except Empty:
            # The game can miss a short excursion outside the grid at low frame rates.
            if not is_window_foreground(self.window) or not Mouse.at(*target):
                raise InterruptedError from None
            Mouse.move_direct(*abs_window_to_monitor((0, 0)))
            time.sleep(0.08)
            try:
                return self._wait_for_item(target, 0.8)
            except Empty as exc:
                raise InterruptedError from exc

    def _wait_for_item(self, target: np.ndarray, timeout: float) -> Item | None:
        messages: Queue[list[str]] = Queue()
        publisher = Publisher()
        if not is_window_foreground(self.window):
            raise InterruptedError
        publisher.subscribe_item(messages.put)
        try:
            Mouse.move_direct(*target)
            lines = messages.get(timeout=timeout)
        finally:
            publisher.unsubscribe_item(messages.put)
        if not messages.empty() or not is_window_foreground(self.window) or not Mouse.at(*target):
            raise InterruptedError
        return parse_item_text(lines)

    def switch_to_tab(self, tab_idx: int) -> bool:
        if not is_window_foreground(self.window):
            return False
        active = self.active_tab()
        if active is None:
            return False
        if active == tab_idx:
            return True
        LOGGER.info(f"Switch Stash Tab to: {tab_idx}")
        x, y, w, h = map(int, get_ui_coordinates().roi.tab_slots)
        tabs = to_grid((x, y, w, h), 1, get_settings().general.max_stash_tabs)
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
