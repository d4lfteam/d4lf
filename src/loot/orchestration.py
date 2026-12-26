import logging
import time

from src.automation import CharInventory, Stash, move_pointer
from src.loot.filter import check_items
from src.perception import abs_window_to_monitor, capture, save_diagnostic
from src.settings import ItemRefreshType, get_settings

LOGGER = logging.getLogger(__name__)


def run_loot_filter(force_refresh: ItemRefreshType = ItemRefreshType.no_refresh, no_match_action: str = "junk") -> None:
    LOGGER.info("Running loot filter")
    move_pointer(*abs_window_to_monitor((0, 0)))
    inv = CharInventory()
    stash = Stash()

    if stash.is_open():
        for tab in get_settings().general.check_chest_tabs:
            if not stash.switch_to_tab(tab):
                return
            time.sleep(0.3)
            if not check_items(stash, force_refresh, stash_is_open=True, no_match_action="junk"):
                return
        move_pointer(*abs_window_to_monitor((0, 0)))
        time.sleep(0.3)
        check_items(inv, force_refresh, stash_is_open=True, no_match_action="junk")
    else:
        if not inv.open():
            save_diagnostic("inventory_not_open", img=capture())
            LOGGER.error("Inventory did not open up")
            return
        check_items(inv, force_refresh, no_match_action=no_match_action)
    move_pointer(*abs_window_to_monitor((0, 0)))
    LOGGER.info("Loot filter done")
