import time
from contextlib import suppress
from dataclasses import fields
from typing import TYPE_CHECKING, Protocol, cast, override

from src.automation import WindowSpec
from src.overlay.settings import InfoSettings
from src.overlay.settings import load_settings as load_info_settings
from src.overlay.settings import save_settings as save_info_settings
from src.overlay.statistics import SessionStats
from src.overlay.widget.shared import BOSS_TIMER_SLOT, TRANSPARENT_KEY, BossTimerContract
from src.perception import game_window_roi
from src.settings import get_settings

if TYPE_CHECKING:
    import tkinter as tk
    from datetime import datetime

    from src.overlay.widget.widget import BossTimerOverlay


# Session totals and exp-capture options are saved by their own writers; the window persists the rest.
_FOREIGN_KEYS = frozenset(
    {"session_total_gold", "session_total_exp", "exp_age_before_refresh", "check_exp_on_inventory_open", "exp_bar_pos"}
)
_OVERLAY_KEYS = tuple(field.name for field in fields(InfoSettings) if field.name not in _FOREIGN_KEYS)


def _window_offset() -> tuple[int, int]:
    roi = game_window_roi()
    return (roi.get("left", 0), roi.get("top", 0)) if roi else (0, 0)


class _OverlayClosed(Protocol):
    def __call__(self, overlay: BossTimerOverlay | None) -> None: ...


class _OverlayCore(BossTimerContract):
    def __init__(self, parent: tk.Misc, on_closed: _OverlayClosed | None = None) -> None:
        super().__init__(parent)
        self._on_closed = on_closed
        self._after_ids: list[str] = []
        self._closing: bool = False
        self._gold_initialized: bool = False
        self._exp_initialized: bool = False
        self._is_dragging: bool = False
        self._menu_vars: list[tk.Variable] = []  # Initialize here to store tk.Variable instances
        self._settings_popup: tk.Toplevel | None = None
        self._last_focus_time: float = time.time()
        self._last_menu_pos: tuple[int, int] = (100, 100)
        self._open_submenus: dict[str, tk.Toplevel] = {}  # To keep track of open submenus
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
        self._update_timers()  # Initial update for timers

        self._session_stats = SessionStats()
        self._session_stats.subscribe()
        self._auto_sync()

    @override
    def destroy(self) -> None:
        """Perform cleanup and unsubscribe from stats on destruction."""
        if self._closing:
            return
        self._closing = True

        # Cancel all pending after calls to avoid Tcl_AsyncDelete errors
        for after_id in self._after_ids:
            with suppress(Exception):
                self.after_cancel(after_id)
        self._after_ids.clear()

        self._destroy_settings_popup()
        self._close_all_submenus()

        self._session_stats.unsubscribe()
        self._menu_vars.clear()

        # The root is the shared UI thread's root, not ours to tear down —
        # only destroy this Toplevel.
        super().destroy()

        if self._on_closed is not None:
            self._on_closed(cast("BossTimerOverlay", self))
        else:
            BOSS_TIMER_SLOT.clear(cast("BossTimerOverlay", self))

    @property
    def _bold_font(self) -> tuple[str, int, str]:
        return (self.settings.font_family, self.settings.font_size, "bold")

    def _apply_loaded_settings(self) -> None:
        # Transition to relative coordinates: Add the current game window offset to the saved position.
        offset_x, offset_y = _window_offset()
        self.x = self.settings.x + offset_x
        self.y = self.settings.y + offset_y

        # In-memory synced data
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
