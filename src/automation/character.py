from src.automation.inventory import Inventory, SlotGrid
from src.perception import SearchArgs
from src.settings import get_settings


class CharInventory(Inventory):
    grid = SlotGrid.CHARACTER
    junk_template = "junk_inv"

    def __init__(self) -> None:
        self.menu_name = "Char_Inventory"
        self.is_open_search_args = SearchArgs(ref=["sort_icon", "sort_icon_hover"], threshold=0.8, roi="sort_icon")
        self.open_hotkey = get_settings().char.inventory
        self.delay = 1  # Needed as they added a "fade-in" for the items
