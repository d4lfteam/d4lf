import logging
import time
from queue import Empty, Queue
from typing import TYPE_CHECKING

import cv2

from src.automation.inventory import Inventory, SlotGrid, named_region
from src.perception import SearchConfig, capture, crop, parse_item_text, run_until_condition, search, tts_items
from src.settings import get_settings, get_ui_coordinates
from src.settings.hotkeys import send

if TYPE_CHECKING:
    import numpy as np

    from src.automation.inventory import ItemSlot
    from src.item import Item
    from src.settings import Template

LOGGER = logging.getLogger(__name__)
OPEN_TIMEOUT = 10
HOVER_SETTLE = 0.1
HOVER_TIMEOUT = 0.4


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

    def read_slot(self, slot: ItemSlot) -> Item | None:
        messages: Queue[list[str]] = Queue()
        lines: list[str] | None = None
        tts_items.subscribe(messages.put)
        try:
            self.hover_item_with_delay(slot)
            time.sleep(HOVER_SETTLE)
            lines = messages.get(timeout=HOVER_TIMEOUT)
            # The pointer can cross other items on the way, so the target is the last one read.
            while not messages.empty():
                lines = messages.get()
        except Empty:
            LOGGER.warning("Skipping an item because the game did not read it out")
        finally:
            tts_items.unsubscribe(messages.put)
        self.require_slot(slot)
        return None if lines is None else parse_item_text(lines)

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
