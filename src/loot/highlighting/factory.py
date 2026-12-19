import numpy as np

from src.automation import SlotGrid
from src.loot.highlighting.overlay import HighlightingVisionMode
from src.loot.vision_mode import create_on_ui_thread
from src.perception import game_window_roi
from src.settings import get_ui_coordinates


def create_highlighting_vision_mode() -> HighlightingVisionMode:
    window_roi = game_window_roi()
    thick = int(window_roi["height"] * 0.0047)
    screen_offset = (window_roi["left"], window_roi["top"])

    common = SlotGrid.CHARACTER.centers() + get_ui_coordinates().pos.possible_centers
    possible_centers = np.array(common + SlotGrid.STASH.centers())
    possible_vendor_centers = np.array(common + SlotGrid.VENDOR.centers())

    return create_on_ui_thread(
        lambda root, canvas: HighlightingVisionMode(
            root, canvas, thick, screen_offset, possible_centers, possible_vendor_centers
        )
    )
