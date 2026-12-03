import logging
import time
import tkinter as tk
from typing import TYPE_CHECKING

from src.automation import WindowSpec
from src.paragon.data import _clamp_int, _load_overlay_settings, _resolve_build_index, load_builds
from src.paragon.overlay.contracts import BuildRow, OverlayConfig, OverlaySettings, ParagonOverlayContract
from src.paragon.overlay.theme import TRANSPARENT_KEY
from src.settings import BASE_DIR, get_settings, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.profiles import ParagonBoardModel

LOGGER = logging.getLogger(__name__)


def _saved[T](value: T | None, default: T) -> T:
    return default if value is None else value


class OverlayCoreMixin(ParagonOverlayContract):
    def __init__(self, parent: tk.Misc, builds: list[BuildRow], *, on_close: Callable[[], None]) -> None:
        super().__init__(parent)
        self._settings: OverlaySettings = _load_overlay_settings()
        self._cfg = OverlayConfig()
        self._on_close = on_close
        self._build_popup: tk.Toplevel | None = None
        self._settings_popup_escape_bind_id: str | None = None
        self._settings_popup_bind_id: str | None = None
        self._build_popup_bind_id: str | None = None
        self._build_popup_escape_bind_id: str | None = None
        self._last_roi = None
        self._last_res = None
        self._border_rect = None
        self._dragging_grid = False
        self._border_grab: int = 12
        self._drag_start_xy: tuple[int, int] = (0, 0)
        self._drag_start_grid: tuple[int, int] = (0, 0)
        self._last_focus_time = time.time()
        self._accent_frame_last: str | None = None
        self._apply_dpi_scaling()

        s = self._settings
        self._cfg.cell_size = _clamp_int(s.get("cell_size"), 10, 80, self._cfg.cell_size)
        self._cfg.cell_size_collapsed = _clamp_int(s.get("cell_size_collapsed"), 8, 50, self._cfg.cell_size_collapsed)
        self._cfg.is_collapsed = _saved(s.get("is_collapsed"), self._cfg.is_collapsed)
        self._cfg.grid_locked = _saved(s.get("grid_locked"), self._cfg.grid_locked)
        self._cfg.gold_frames = _saved(s.get("gold_frames"), self._cfg.gold_frames)

        self._config_loader = get_settings()
        self._config_listener: Callable[[set[str] | frozenset[str]], None] = self._on_config_changed
        self._config_loader.register_change_listener(self._config_listener)
        self._res = get_ui_coordinates()
        self._win_spec = WindowSpec(self._config_loader.advanced_options.process_name)
        self.builds = builds

        # Fall back to profile or index for settings saved without a stable build identity.
        self.current_build_idx = _resolve_build_index(
            self.builds, profile_name=s.get("profile"), build_name=s.get("build_name"), fallback_idx=s.get("build_idx")
        )
        self.boards: list[ParagonBoardModel] = self.builds[self.current_build_idx]["boards"]
        self.selected_board_idx = _clamp_int(s.get("board_idx"), 0, len(self.boards) - 1, 0)

        self.grid_x = _saved(s.get("grid_x"), self._cfg.panel_w + 24)
        self.grid_y = _saved(s.get("grid_y"), 24)
        self.grid_x_collapsed = _saved(s.get("grid_x_collapsed"), self._cfg.grid_x_collapsed_default)
        self.grid_y_collapsed = _saved(s.get("grid_y_collapsed"), self._cfg.grid_y_collapsed_default)

        size = max(12, int(14 * self._cfg.ui_scale)) + 2
        asset_dir = BASE_DIR / "assets" / "paragon"
        locked = tk.PhotoImage(master=self, file=asset_dir / "grid-locked.png")
        unlocked = tk.PhotoImage(master=self, file=asset_dir / "grid-unlocked.png")
        factor = max(1, round(locked.width() / size))
        self._lock_img_cache = {True: locked.subsample(factor), False: unlocked.subsample(factor)}

        self.title("D4LF Paragon Overlay")
        self.attributes("-topmost", 1)
        self.attributes("-alpha", self._cfg.window_alpha)
        self.overrideredirect(boolean=True)
        self.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
        self.configure(bg=TRANSPARENT_KEY)
        self.protocol("WM_DELETE_WINDOW", self.close)

        self._build_ui()
        self._bind_events()
        self._apply_geometry()
        self._refresh_lists()
        self.redraw()

        self.after(self._cfg.poll_ms, self._poll_window_state)
        self.after(100, self._poll_click_through)

    def _reload_profiles(self) -> None:
        if not (new_builds := load_builds()):
            return
        current_build = self.builds[self.current_build_idx]
        self.builds = new_builds
        self.current_build_idx = _resolve_build_index(
            self.builds,
            profile_name=current_build["profile"],
            build_name=current_build["name"],
            fallback_idx=self.current_build_idx,
        )
        self.boards = self.builds[self.current_build_idx]["boards"]
        self.selected_board_idx = min(self.selected_board_idx, max(0, len(self.boards) - 1))
        self._refresh_lists()
        self.redraw()
        self._persist_state()
