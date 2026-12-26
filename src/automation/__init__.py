from src.automation.character import CharInventory
from src.automation.inventory import Inventory, ItemSlot, SlotGrid, TransferGrid
from src.automation.loot_mover import move_items_to_inventory, move_items_to_stash
from src.automation.mouse import Mouse
from src.automation.process import kill_thread, safe_exit
from src.automation.stash import Stash, selected_tab
from src.automation.window import WindowSpec, is_self_foreground, is_window_foreground, start_detecting_window

move_pointer = Mouse.move
click_pointer = Mouse.click
pointer_position = Mouse.get_position

__all__ = [
    "CharInventory",
    "Inventory",
    "ItemSlot",
    "SlotGrid",
    "Stash",
    "TransferGrid",
    "WindowSpec",
    "click_pointer",
    "is_self_foreground",
    "is_window_foreground",
    "kill_thread",
    "move_items_to_inventory",
    "move_items_to_stash",
    "move_pointer",
    "pointer_position",
    "safe_exit",
    "selected_tab",
    "start_detecting_window",
]
