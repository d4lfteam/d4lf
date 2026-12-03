import time
from dataclasses import fields
from typing import TYPE_CHECKING, cast, override

from src.automation import WindowSpec
from src.overlay.settings import InfoSettings
from src.overlay.settings import load_settings as load_info_settings
from src.overlay.settings import save_settings as save_info_settings
from src.overlay.statistics import SessionStats
from src.overlay.widget.shared import TRANSPARENT_KEY, BossTimerContract
from src.perception import game_window_roi
from src.settings import get_settings

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable
    from datetime import datetime

    from src.overlay.widget.widget import BossTimerOverlay


# Session totals and exp-capture options are saved by their own writers; the window persists the rest.
_FOREIGN_KEYS = frozenset(
    {"session_total_gold", "session_total_exp", "exp_age_before_refresh", "check_exp_on_inventory_open", "exp_bar_pos"}
)
_OVERLAY_KEYS = tuple(field.name for field in fields(InfoSettings) if field.name not in _FOREIGN_KEYS)


def _window_offset() -> tuple[int, int]:
    roi = game_window_roi()
    return roi["left"], roi["top"]


class _OverlayCore(BossTimerContract):
    def __init__(self, parent: tk.Misc, on_closed: Callable[[BossTimerOverlay], None]) -> None:
        super().__init__(parent)
        self._on_closed = on_closed
        self._timer_id: str
        self._closing: bool = False
        self._gold_initialized: bool = False
        self._exp_initialized: bool = False
        self._is_dragging: bool = False
        self._settings_popup: tk.Toplevel | None = None
        self._last_focus_time: float = time.time()
        self._last_menu_pos: tuple[int, int] = (100, 100)
        self._open_submenus: dict[str, tk.Toplevel] = {}
        self.settings: InfoSettings
        self.x: int
        self.y: int
        self.synced_wb: tuple[datetime, str] | None
        self.synced_legion: datetime | None
        self.synced_helltide: datetime | None
        self.labels_to_resize: list[tk.Label] = []

        self.title("D4LF Boss Timer")
        self.attributes("-topmost", 1)
        self.overrideredirect(boolean=True)
        self.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
        self.configure(bg=TRANSPARENT_KEY)

        self._win_spec = WindowSpec(get_settings().advanced_options.process_name)

        self.settings = load_info_settings()
        self._apply_loaded_settings()

        self._flash_toggle = False
        self._setup_ui()
        self._bind_events()
        self._update_timers()

        self._session_stats = SessionStats()
        self._session_stats.subscribe()
        self._auto_sync()

    @override
    def destroy(self) -> None:
        if self._closing:
            return
        self._closing = True

        # Cancel the pending timer to avoid Tcl_AsyncDelete errors
        self.after_cancel(self._timer_id)
        self._session_stats.unsubscribe()

        # The root is the shared UI thread's root, not ours to tear down —
        # only destroy this Toplevel.
        super().destroy()
        self._on_closed(cast("BossTimerOverlay", self))

    @property
    def _bold_font(self) -> tuple[str, int, str]:
        return (self.settings.font_family, self.settings.font_size, "bold")

    def _apply_loaded_settings(self) -> None:
        offset_x, offset_y = _window_offset()
        self.x = self.settings.x + offset_x
        self.y = self.settings.y + offset_y

        self.synced_wb = None
        self.synced_legion = None
        self.synced_helltide = None

        stats = SessionStats()
        self._gold_initialized = self.settings.capture_gold_stats and stats.last_gold is not None
        self._exp_initialized = self.settings.capture_exp_stats and stats.last_exp is not None

    def _save_settings(self) -> None:
        offset_x, offset_y = _window_offset()
        self.settings.x = self.winfo_x() - offset_x
        self.settings.y = self.winfo_y() - offset_y
        save_info_settings(self.settings, *_OVERLAY_KEYS)
