import time
import tkinter as tk

from src.automation import WindowSpec, is_self_foreground, is_window_foreground
from src.settings import get_settings

FOCUS_HYSTERESIS_SECONDS = 0.75

TRANSPARENT_KEY = "#ff00ff"
CARD_BG = "#151515"
TEXT = "#ffffff"
MUTED = "#cfcfcf"
GOLD = "#cfa15b"
GREEN = "#34C410"
BLUE = "#56B4E9"


class OverlayWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, title: str) -> None:
        super().__init__(parent)
        self.title(title)
        self.attributes("-topmost", 1)
        self.overrideredirect(boolean=True)
        self.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.configure(bg=TRANSPARENT_KEY)
        self._win_spec = WindowSpec(get_settings().advanced_options.process_name)
        self._last_focus_time = time.time()

    def _update_visibility(self, *, interacting: bool) -> bool:
        foreground = interacting or is_self_foreground() or is_window_foreground(self._win_spec)
        now = time.time()
        if foreground:
            self._last_focus_time = now

        # Stay visible briefly after focus loss to prevent a flash when the user releases the overlay.
        visible = now - self._last_focus_time < FOCUS_HYSTERESIS_SECONDS
        if visible and self.state() == "withdrawn":
            self.deiconify()
        elif not visible and self.state() != "withdrawn":
            self.withdraw()
        return foreground


def create_popup(master: tk.Misc, border: str = GOLD, border_width: int = 1) -> tk.Toplevel:
    popup = tk.Toplevel(master)
    popup.overrideredirect(boolean=True)
    popup.attributes("-topmost", 1)
    popup.configure(bg=CARD_BG, highlightthickness=border_width, highlightbackground=border)
    return popup


def is_descendant(child: tk.Misc | None, parent: tk.Misc) -> bool:
    while child is not None:
        if child is parent:
            return True
        child = child.master
    return False
