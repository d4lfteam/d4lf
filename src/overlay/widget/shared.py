import logging
import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop import OverlayContract, OverlaySlot

if TYPE_CHECKING:
    from datetime import datetime

    from src.automation import WindowSpec
    from src.overlay.settings import InfoSettings
    from src.overlay.widget.widget import BossTimerOverlay

LOGGER = logging.getLogger(__name__)

TRANSPARENT_KEY = "#ff00ff"
CARD_BG = "#151515"
TEXT = "#ffffff"
MUTED = "#cfcfcf"
ACCENT_GOLD = "#cfa15b"
ACCENT_GREEN = "#34C410"
ACCENT_BLUE = "#56B4E9"


BOSS_TIMER_SLOT: OverlaySlot[BossTimerOverlay] = OverlaySlot()


def create_popup(master: tk.Misc) -> tk.Toplevel:
    popup = tk.Toplevel(master)
    popup.overrideredirect(boolean=True)
    popup.attributes("-topmost", 1)
    popup.configure(bg=CARD_BG, highlightthickness=1, highlightbackground=ACCENT_GOLD)
    return popup


class BossTimerContract(OverlayContract):
    _gold_initialized: bool
    _exp_initialized: bool
    _is_dragging: bool
    _last_focus_time: float
    _settings_popup: tk.Toplevel | None
    _win_spec: WindowSpec
    settings: InfoSettings
    synced_wb: tuple[datetime, str] | None
    synced_legion: datetime | None


ACCENT = ACCENT_GOLD
LEGION_BLUE = ACCENT_BLUE
HELLTIDE_RED = "#ff4d4d"
WB_ORANGE = "#e67e22"
WARNING_ORANGE = "#ff9900"
ACTIVE_GREEN = ACCENT_GREEN
PROGRESS_YELLOW = "#ffff00"
