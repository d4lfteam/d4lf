import logging
import time
from typing import TYPE_CHECKING, override

from src.automation.inventory import Inventory, SlotGrid
from src.perception import run_until_condition
from src.settings import get_settings
from src.settings.hotkeys import send

if TYPE_CHECKING:
    from src.automation.inventory import ItemSlot
    from src.item import Item

LOGGER = logging.getLogger(__name__)
OPEN_TIMEOUT = 10


class CharInventory(Inventory):
    menu_name = "Char_Inventory"
    grid = SlotGrid.CHARACTER
    sort_icon = "sort_icon"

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
