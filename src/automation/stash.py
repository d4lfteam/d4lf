import logging
import time

from src.automation.inventory import Inventory, SlotGrid
from src.automation.mouse import Mouse
from src.perception import SearchArgs, window_to_monitor
from src.settings import get_settings, get_ui_coordinates

LOGGER = logging.getLogger(__name__)


class Stash(Inventory):
    grid = SlotGrid.STASH
    junk_template = "junk_stash"

    def __init__(self) -> None:
        self.menu_name = "Stash"
        self.is_open_search_args = SearchArgs(
            ref=["stash_menu_icon", "stash_menu_icon_medium"], threshold=0.8, roi="stash_menu_icon", use_grayscale=True
        )

    @staticmethod
    def switch_to_tab(tab_idx: int) -> None:
        LOGGER.info(f"Switch Stash Tab to: {tab_idx}")
        x, y, w, h = get_ui_coordinates().roi.tab_slots
        section_length = w // get_settings().general.max_stash_tabs
        Mouse.move(*window_to_monitor((x + (tab_idx + 0.5) * section_length, y + h // 2)), randomize=2)
        Mouse.click("left")
        time.sleep(0.2)
