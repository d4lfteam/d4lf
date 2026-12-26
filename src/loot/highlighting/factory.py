from src.loot.highlighting.overlay import HighlightingVisionMode
from src.loot.highlighting.worker import slot_centers
from src.loot.vision_mode import create_on_ui_thread
from src.perception import game_window_roi


def create_highlighting_vision_mode() -> HighlightingVisionMode:
    window_roi = game_window_roi()
    thick = int(window_roi["height"] * 0.0047)
    screen_offset = (window_roi["left"], window_roi["top"])

    possible_centers, possible_vendor_centers = slot_centers()

    return create_on_ui_thread(
        lambda root, canvas: HighlightingVisionMode(
            root, canvas, thick, screen_offset, possible_centers, possible_vendor_centers
        )
    )
