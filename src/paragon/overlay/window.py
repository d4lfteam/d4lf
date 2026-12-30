import ctypes
import logging
import sys
import threading
import tkinter as tk
from typing import TYPE_CHECKING, ClassVar

from src.desktop import (
    BLUE,
    CARD_BG,
    GOLD,
    GREEN,
    MUTED,
    TEXT,
    TRANSPARENT_KEY,
    OverlayWindow,
    call_on_ui_thread,
    get_root,
    is_descendant,
    post_to_ui_thread,
)
from src.paragon.overlay.data import (
    Build,
    OverlaySettings,
    compact_view,
    format_board_display_text,
    format_build_display_name,
    full_view,
    load_builds,
)
from src.paragon.overlay.grid import ParagonGrid
from src.paragon.overlay.menus import SettingsPanel, open_build_menu
from src.paragon.overlay.widgets import SELECT_BG, Scale, create_button, create_label, create_scroll_area
from src.perception import game_window_roi
from src.settings import get_settings, get_ui_coordinates

if sys.platform == "win32":
    import win32con
    import win32gui

if TYPE_CHECKING:
    from collections.abc import Callable
    from collections.abc import Set as AbstractSet

LOGGER = logging.getLogger(__name__)

TK_BASELINE_SCALING = 96 / 72


class ParagonOverlay(OverlayWindow):
    current: ClassVar[ParagonOverlay | None] = None
    builds: list[Build]

    def __init__(self, parent: tk.Misc, builds: list[Build], *, on_close: Callable[[], None]) -> None:
        super().__init__(parent, "D4LF Paragon Overlay")
        self.attributes("-alpha", 0.86)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.tk.call("tk", "scaling", TK_BASELINE_SCALING)
        dpi = int(ctypes.windll.user32.GetDpiForWindow(self.winfo_id()))
        self.scale = Scale(max(0.75, min(4.0, dpi / 96)))
        self._panel_width = round(370 * self.scale.factor)
        default_view = full_view(self._panel_width + 24, 24, self.scale.factor)
        self.settings = OverlaySettings(default_view, compact_view(self.scale.factor))
        self._on_close = on_close
        self._build_menu: tk.Toplevel | None = None

        self._build_ui()
        self._set_builds(builds)
        self._apply_geometry()
        self.bind("<Button-1>", self._on_click)
        self.bind("<Escape>", lambda _: self.close_menus())
        get_settings().register_change_listener(self._on_config_changed)
        self.after(250, self._poll_window_state)
        self.after(100, self._poll_click_through)

    def close(self) -> None:
        try:
            get_settings().unregister_change_listener(self._on_config_changed)
            self.settings.save()
            self.destroy()
        finally:
            ParagonOverlay.current = None
            # The overlay worker thread blocks until this fires, so it must run even if teardown fails.
            self._on_close()

    @property
    def accent(self) -> str:
        if self.settings.gold_frames:
            return GOLD
        return BLUE if get_settings().general.colorblind_mode else GREEN

    def create_card(self, parent: tk.Misc) -> tk.Frame:
        accent, width = self.accent, self.scale.border(1)
        return tk.Frame(parent, bg=CARD_BG, highlightthickness=width, highlightbackground=accent, highlightcolor=accent)

    def _build_ui(self) -> None:
        px, font = self.scale.px, self.scale.font
        self.canvas = ParagonGrid(self, self.settings, self.scale.border(6))
        self.canvas.pack(fill="both", expand=True)
        panel = tk.Frame(self, bg=TRANSPARENT_KEY)
        panel.place(x=0, y=0, width=self._panel_width, relheight=1.0)

        title_card = self.create_card(panel)
        title_card.pack(fill="x", padx=px(10), pady=(px(10), px(8)))
        self._title = create_label(title_card, font=font(13, "bold"), wraplength=max(200, self._panel_width - 40))
        self._title.pack(fill="x", padx=px(12), pady=(0, px(4)))
        mode_row = tk.Frame(title_card, bg=CARD_BG)
        mode_row.pack(fill="x", padx=px(12))
        self._mode_label = create_label(mode_row, fg=MUTED, font=font(9))
        self._mode_label.pack(side="left")
        self._mode_button = create_button(
            mode_row, "", self._toggle_collapsed, font=font(12, "bold"), padx=px(8), pady=px(2)
        )
        self._mode_button.pack(side="left", padx=(px(8), 0))
        self._show_mode()

        button_card = self.create_card(panel)
        button_card.pack(fill="x", padx=px(10), pady=(0, px(8)))
        button_row = tk.Frame(button_card, bg=CARD_BG)
        button_row.pack(expand=True, fill="both", padx=px(12), pady=px(8))
        self._settings_button = create_button(
            button_row, "Settings⚙ ▼", self._toggle_settings_panel, font=font(12, "bold"), padx=px(10), pady=px(6)
        )
        self._settings_button.pack(side="left", padx=px(4))
        self._builds_button = create_button(
            button_row, "Builds ▼", self._toggle_build_menu, font=font(12, "bold"), padx=px(12), pady=px(6)
        )
        self._builds_button.pack(side="right", padx=px(5))

        boards_canvas, self._board_list = create_scroll_area(panel, TRANSPARENT_KEY)
        boards_canvas.pack(fill="both", expand=True, padx=px(10), pady=(0, px(12)))
        boards_canvas.bind(
            "<MouseWheel>", lambda event: boards_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        )
        self._settings_panel = SettingsPanel(self)
        self._framed: list[tk.Widget] = [title_card, button_card, self._settings_panel]

    def _set_builds(self, builds: list[Build]) -> None:
        self.builds = builds
        self._show_build(self.settings.resolve_build(builds), self.settings.board_idx)

    def _show_build(self, build_idx: int, board_idx: int) -> None:
        build = self.builds[build_idx]
        self.settings.select(build, build_idx, min(board_idx, len(build.boards) - 1))
        self._title.config(text=format_build_display_name(build.name))
        self._builds_button.config(state=tk.NORMAL if len(self.builds) > 1 else tk.DISABLED)

        for card in self._board_list.winfo_children():
            card.destroy()
        self._board_cards = [self._create_board_card(format_board_display_text(board)) for board in build.boards]
        for idx, card in enumerate(self._board_cards):
            card.bind("<Button-1>", lambda _, idx=idx: self._select_board(idx))
        self._show_board()

    def _create_board_card(self, text: str) -> tk.Label:
        card = create_label(
            self._board_list,
            text,
            font=self.scale.font(10, "bold"),
            wraplength=max(200, self._panel_width - 40),
            padx=15,
            pady=17,
            highlightthickness=self.scale.border(1),
            highlightbackground=self.accent,
            highlightcolor=self.accent,
        )
        card.pack(fill="x", pady=8)
        return card

    def _show_board(self) -> None:
        for idx, card in enumerate(self._board_cards):
            selected = idx == self.settings.board_idx
            card.config(bg=SELECT_BG if selected else CARD_BG, fg=GOLD if selected else TEXT)
        self.redraw()

    def select_build(self, build_idx: int) -> None:
        self._show_build(build_idx, 0)
        self.settings.save()

    def _select_board(self, board_idx: int) -> None:
        self.settings.board_idx = board_idx
        self._show_board()
        self.settings.save()

    def reload_profiles(self) -> None:
        if builds := load_builds():
            self._set_builds(builds)
            self.settings.save()

    def redraw(self) -> None:
        board = self.builds[self.settings.build_idx].boards[self.settings.board_idx]
        self.canvas.redraw(board.nodes, self.accent)

    def _show_mode(self) -> None:
        collapsed = self.settings.is_collapsed
        self._mode_label.config(text="Compact View" if collapsed else "Full View")
        self._mode_button.config(text="⤢" if collapsed else "⤡")

    def _toggle_collapsed(self) -> None:
        self.settings.is_collapsed = not self.settings.is_collapsed
        self._show_mode()
        self.redraw()
        self.settings.save()

    def zoom_grid(self, delta: int) -> None:
        self.settings.view.zoom(delta)
        self.redraw()
        self.settings.save()

    def move_grid(self, dx: int, dy: int) -> None:
        self.canvas.shift(dx, dy)
        self.settings.save()

    def reset_grid(self) -> None:
        margin = round(24 * self.scale.factor)
        self.settings.full = full_view(self._panel_width + margin, margin, self.scale.factor)
        self.settings.compact = compact_view(self.scale.factor)
        self.redraw()
        self.settings.save()

    def toggle_grid_lock(self) -> None:
        self.settings.grid_locked = not self.settings.grid_locked
        self.settings.save()
        self._update_click_through()

    def toggle_gold_frames(self) -> None:
        self.settings.gold_frames = not self.settings.gold_frames
        self.settings.save()
        self._apply_accent()

    def _on_config_changed(self, changed_keys: AbstractSet[str]) -> None:
        if "general.colorblind_mode" in changed_keys:
            post_to_ui_thread(self._apply_colorblind_mode)

    def _apply_colorblind_mode(self) -> None:
        # Config listeners fire on other threads and can race the overlay closing.
        if self.winfo_exists():
            self._apply_accent()
            colorblind = "on" if get_settings().general.colorblind_mode else "off"
            LOGGER.info("Applied live Paragon overlay colorblind mode: %s", colorblind)

    def _apply_accent(self) -> None:
        accent = self.accent
        for widget in (*self._framed, *self._board_cards):
            widget.configure({"highlightbackground": accent, "highlightcolor": accent})
        if self._build_menu is not None:
            self._build_menu.configure(highlightbackground=accent, highlightcolor=accent)
        self.redraw()

    def close_menus(self) -> None:
        self._settings_panel.place_forget()
        self._settings_button.config(fg=TEXT)
        self._close_build_menu()

    def _close_build_menu(self) -> None:
        if self._build_menu is not None:
            self._build_menu.destroy()
            self._build_menu = None
        self._builds_button.config(fg=TEXT)

    def _toggle_settings_panel(self) -> None:
        was_open = self._settings_panel.winfo_ismapped()
        self.close_menus()
        if not was_open:
            self._settings_panel.show_below(self._settings_button)
            self._settings_button.config(fg=GOLD)

    def _toggle_build_menu(self) -> None:
        was_open = self._build_menu is not None
        self.close_menus()
        if not was_open:
            self._build_menu = open_build_menu(self, self._builds_button)
            self._builds_button.config(fg=GOLD)

    def _on_click(self, event: tk.Event) -> None:
        opener = self._builds_button if self._build_menu is not None else self._settings_button
        if event.widget is not opener and not is_descendant(event.widget, self._settings_panel):
            self.close_menus()

    def _menu_open(self) -> bool:
        return self._build_menu is not None or bool(self._settings_panel.winfo_ismapped())

    def _game_rect(self) -> tuple[int, int, int, int]:
        roi = game_window_roi()
        if roi["width"] > 0:
            return roi["left"], roi["top"], roi["width"], roi["height"]
        width, height = get_ui_coordinates().resolution
        return 0, 0, width, height

    def _apply_geometry(self) -> None:
        self._applied_rect = left, top, width, height = self._game_rect()
        self.geometry(f"{width}x{height}+{left}+{top}")

    def _poll_window_state(self) -> None:
        self.after(250, self._poll_window_state)
        foreground = self._update_visibility(interacting=self.canvas.dragging or self._menu_open())
        if foreground and self._game_rect() != self._applied_rect:
            self._close_build_menu()
            self._apply_geometry()

    def _poll_click_through(self) -> None:
        self.after(100, self._poll_click_through)
        self._update_click_through()

    def _update_click_through(self) -> None:
        if not self.settings.grid_locked:
            self._set_click_through(enabled=False)
        elif self.winfo_viewable():
            x, y = self.winfo_pointerx() - self.winfo_rootx(), self.winfo_pointery() - self.winfo_rooty()
            over_panel = 0 <= x < self._panel_width and 0 <= y < self.winfo_height()
            self._set_click_through(enabled=not (over_panel or self._menu_open()))

    def _set_click_through(self, *, enabled: bool) -> None:
        if sys.platform != "win32":
            return
        hwnd = win32gui.GetAncestor(self.winfo_id(), win32con.GA_ROOT)
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        new_styles = styles | win32con.WS_EX_TRANSPARENT if enabled else styles & ~win32con.WS_EX_TRANSPARENT
        if new_styles != styles:
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_styles)
            flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED
            win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, flags)


def run_paragon_overlay() -> None:
    if not (builds := load_builds()):
        LOGGER.warning("No Paragon data found in loaded profiles.")
        return

    closed = threading.Event()

    def create() -> None:
        ParagonOverlay.current = ParagonOverlay(get_root(), builds, on_close=closed.set)

    call_on_ui_thread(create)
    # The caller uses the worker's lifetime to tell whether the overlay session is open.
    closed.wait()


def request_close() -> None:
    def close() -> None:
        if (overlay := ParagonOverlay.current) is not None:
            overlay.close()

    post_to_ui_thread(close)
