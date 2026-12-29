import threading
import time

from src.automation import move_pointer
from src.overlay.settings import InfoSettings, load_settings
from src.overlay.statistics import SessionStats
from src.perception import abs_window_to_monitor, game_window_roi, window_to_monitor
from src.settings import get_settings
from src.singleton import singleton
lazy from src.overlay.window import is_open


def _hover_experience_balance(config: InfoSettings) -> None:
    if config.exp_bar_pos is not None:
        x1, y1, x2, y2 = config.exp_bar_pos
        move_pointer(*window_to_monitor((x1, y1)))
        time.sleep(0.1)
        move_pointer(*window_to_monitor((x2, y2)))
        return
    roi = game_window_roi()
    move_pointer(*window_to_monitor((roi["width"] // 2, roi["height"] - 10)))


@singleton
class InventoryExpTracker:
    def __init__(self) -> None:
        self.last_hover_time = 0.0
        self.hover_active = False

    def on_inventory_open(self) -> None:
        if self.hover_active or not is_open():
            return
        config = load_settings()
        if not config.capture_exp_stats or not config.check_exp_on_inventory_open:
            return
        age = config.exp_age_before_refresh
        if age == -1 or get_settings().advanced_options.vision_mode_only:
            return
        now = time.time()
        interval = age * 60 if SessionStats().last_exp is not None else 2.0
        if now - self.last_hover_time < interval:
            return

        def task() -> None:
            try:
                self.hover_active = True
                time.sleep(0.5)
                _hover_experience_balance(config)
                move_pointer(*abs_window_to_monitor((0, 0)))
            finally:
                self.hover_active = False

        self.last_hover_time = now
        threading.Thread(target=task, daemon=True).start()
