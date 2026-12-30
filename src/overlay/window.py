import time
import tkinter as tk
from dataclasses import fields
from datetime import UTC, datetime, timedelta
from tkinter.font import Font
from typing import ClassVar, Literal, override

from src.desktop import (
    BLUE,
    CARD_BG,
    GOLD,
    TEXT,
    OverlayWindow,
    call_on_ui_thread,
    get_root,
    is_descendant,
    post_to_ui_thread,
)
from src.loot import get_filter_colors
from src.overlay.menu import SettingsMenu
from src.overlay.schedule import expansion_helltide, helltide, until_legion, until_world_boss
from src.overlay.settings import InfoSettings, load_settings, save_settings
from src.overlay.statistics import SessionStats, StatsSnapshot
from src.overlay.tracking import InventoryExpTracker
from src.perception import game_window_roi
from src.settings import get_settings

HELLTIDE_RED = "#ff4d4d"
WB_ORANGE = "#e67e22"
WARNING_ORANGE = "#ff9900"
PROGRESS_YELLOW = "#ffff00"

# Session totals are saved by the statistics; the window persists the rest.
_WINDOW_KEYS = tuple(field.name for field in fields(InfoSettings) if not field.name.startswith("session_total_"))


class _Row(tk.Frame):
    def __init__(self, parent: tk.Misc, font: Font, color: str, *stats: tuple[str, str]) -> None:
        super().__init__(parent, bg=CARD_BG)
        self._titles = [title for title, _ in stats]
        self._title_labels = [tk.Label(self, bg=CARD_BG, fg=color, font=font) for _ in stats]
        self.values = [tk.Label(self, text=value, bg=CARD_BG, fg=TEXT, font=font) for _, value in stats]

    def arrange(self, *shown: bool) -> None:
        separator = ""
        for title, label, value, show in zip(self._titles, self._title_labels, self.values, shown, strict=True):
            label.pack_forget()
            value.pack_forget()
            if show:
                label.config(text=separator + title)
                label.pack(side="left")
                value.pack(side="left")
                separator = "|"

    def update_values(self, *values: int | None) -> bool:
        for label, value in zip(self.values, values, strict=True):
            if value is not None:
                label.config(text=f"{value:,}")
        return any(value is not None for value in values)


class BossTimerOverlay(OverlayWindow):
    current: ClassVar[BossTimerOverlay | None] = None

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, "D4LF Boss Timer")
        self.settings = settings = load_settings()
        self.font = Font(self, family=settings.font_family, size=settings.font_size, weight="bold")
        self._stats = stats = SessionStats()
        self._gold_initialized = settings.capture_gold_stats and stats.last_gold is not None
        self._exp_initialized = settings.capture_exp_stats and stats.last_exp is not None
        self._menu: SettingsMenu | None = None
        self._menu_position = (100, 100)
        self._drag_offset: tuple[int, int] | None = None
        self._flash_toggle = False

        self._build_ui()
        roi = game_window_roi()
        self.geometry(f"+{settings.x + roi['left']}+{settings.y + roi['top']}")
        self.bind("<Button-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._stop_drag)
        self.bind("<Button-3>", self._on_right_click)

        self._update_timers()
        stats.subscribe(self._publish_stats)

    @override
    def destroy(self) -> None:
        self.after_cancel(self._timer_id)
        self._stats.unsubscribe()
        super().destroy()
        BossTimerOverlay.current = None

    def _build_ui(self) -> None:
        colors = get_filter_colors()
        if get_settings().general.colorblind_mode:
            wb_fg, exp_fg, helltide_fg, gold_fg = colors.codex_upgrade, colors.matched, colors.no_match, colors.matched
        else:
            wb_fg, exp_fg, helltide_fg, gold_fg = WB_ORANGE, BLUE, HELLTIDE_RED, GOLD

        self._frame = frame = tk.Frame(self, bg=CARD_BG, highlightthickness=1, highlightbackground=colors.matched)
        frame.pack(padx=5, pady=5)
        self._world_boss = _Row(frame, self.font, wb_fg, ("World Boss:", "--:--:--"))
        self._legion = _Row(frame, self.font, exp_fg, ("Legion:", "--:--:--"))
        self._helltide = _Row(frame, self.font, helltide_fg, ("Helltide:", "--:--:--"))
        self._expansion_helltide = _Row(frame, self.font, helltide_fg, ("Nahantu/Skovos Helltide:", "--:--:--"))
        gold_values = ("Pending", f"{self._stats.total_gold:,}") if self.settings.capture_gold_stats else ("0", "0")
        exp_values = ("Pending", f"{self._stats.total_exp:,}") if self.settings.capture_exp_stats else ("0", "0")
        self._gold = _Row(frame, self.font, gold_fg, ("GPH:", gold_values[0]), ("Gained:", gold_values[1]))
        self._exp = _Row(frame, self.font, exp_fg, ("EPH:", exp_values[0]), ("Exp:", exp_values[1]))
        self._level = _Row(frame, self.font, exp_fg, ("T2L:", "-"), ("Next Scan:", "Ready"))
        self._repack()

    def _repack(self) -> None:
        settings = self.settings
        gold, exp = settings.capture_gold_stats, settings.capture_exp_stats
        if gold and not self._gold_initialized:
            self._gold.values[0].config(text="Pending")
        if exp and not self._exp_initialized:
            self._exp.values[0].config(text="Pending")

        vertical = settings.orientation == "vertical"
        side: Literal["top", "left"] = "top" if vertical else "left"
        anchor: Literal["w", "center"] = "w" if vertical else "center"
        for row, shown in (
            (self._world_boss, [settings.show_wb]),
            (self._legion, [settings.show_legion]),
            (self._helltide, [settings.show_ht]),
            (self._expansion_helltide, [settings.show_ht]),
            (self._gold, [gold and settings.show_gph, gold and settings.show_total_gold]),
            (self._exp, [exp and settings.show_eph, exp and settings.show_total_exp]),
            (self._level, [exp and settings.show_t2l, exp and settings.show_next_scan]),
        ):
            row.arrange(*shown)
            row.pack_forget()
            if any(shown):
                row.pack(side=side, anchor=anchor, padx=2)

    def apply_settings(self) -> None:
        roi = game_window_roi()
        self.settings.x = self.winfo_x() - roi["left"]
        self.settings.y = self.winfo_y() - roi["top"]
        self.font.config(family=self.settings.font_family, size=self.settings.font_size)
        self._frame.config(highlightbackground=get_filter_colors().matched)
        self._repack()
        save_settings(self.settings, *_WINDOW_KEYS)

    def reset_gold(self) -> None:
        self._gold_initialized = False
        self._stats.reset_gold()

    def reset_exp(self) -> None:
        self._exp_initialized = False
        self._stats.reset_exp()

    def _on_right_click(self, event: tk.Event) -> None:
        self._menu_position = (event.x_root, event.y_root)
        self.open_menu()

    def open_menu(self) -> None:
        self.close_menu()
        self._menu = SettingsMenu(self, self._menu_position)

    def close_menu(self) -> None:
        # Submenus are nested inside the popup, so destroying it tears them down as well.
        if self._menu is not None:
            self._menu.popup.destroy()
            self._menu = None

    def check_menu_focus(self) -> None:
        if self._menu is not None and not is_descendant(self.focus_get(), self._menu.popup):
            self.close_menu()

    def _start_drag(self, event: tk.Event) -> None:
        if not self.settings.locked:
            self._drag_offset = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())
            self.config(cursor="fleur")

    def _drag(self, event: tk.Event) -> None:
        if self._drag_offset is not None:
            self.geometry(f"+{event.x_root - self._drag_offset[0]}+{event.y_root - self._drag_offset[1]}")

    def _stop_drag(self, _: tk.Event) -> None:
        self._drag_offset = None
        self.config(cursor="")
        self.apply_settings()

    def _update_timers(self) -> None:
        self._update_visibility(interacting=self._drag_offset is not None or self._menu is not None)
        if self.state() == "withdrawn":
            self._timer_id = self.after(500, self._update_timers)
            return

        now = datetime.now(UTC)
        self._flash_toggle = not self._flash_toggle
        matched = get_filter_colors().matched
        self._show_timer(self._world_boss, until_world_boss(now), matched)
        self._show_timer(self._legion, until_legion(now), matched)
        for row, (remaining, active) in (
            (self._helltide, helltide(now)),
            (self._expansion_helltide, expansion_helltide(now)),
        ):
            self._show_timer(row, remaining, PROGRESS_YELLOW if active else matched, 300 if active else 60)
        self._level.values[1].config(text=self._next_scan_text())
        self._timer_id = self.after(250, self._update_timers)

    def _show_timer(self, row: _Row, remaining: timedelta, color: str, flash_seconds: int = 300) -> None:
        if remaining.total_seconds() < flash_seconds:
            color = WARNING_ORANGE if self._flash_toggle else TEXT
        row.values[0].config(text=str(remaining).split(".")[0], fg=color)

    def _next_scan_text(self) -> str:
        if not self.settings.check_exp_on_inventory_open:
            return "Off"
        if self.settings.exp_age_before_refresh == -1:
            return "Never"
        next_scan = InventoryExpTracker().last_hover_time + self.settings.exp_age_before_refresh * 60
        remaining = next_scan - time.time()
        if self._stats.last_exp is None or remaining <= 0:
            return "Ready"
        minutes, seconds = divmod(int(remaining), 60)
        return f"{minutes}m {seconds}s" if minutes > 0 else f"{seconds}s"

    def _publish_stats(self, snapshot: StatsSnapshot) -> None:
        # Posting instead of blocking: stats resets are triggered from the UI thread itself.
        post_to_ui_thread(lambda: self._update_stats(snapshot))

    def _update_stats(self, snapshot: StatsSnapshot) -> None:
        # Stats arrive from the publisher thread and can land after the overlay was closed.
        if not self.winfo_exists():
            return
        initialized_before = (self._gold_initialized, self._exp_initialized)
        if self.settings.capture_gold_stats:
            self._gold_initialized |= self._gold.update_values(snapshot.gph, snapshot.total_gained)
        if self.settings.capture_exp_stats:
            self._exp_initialized |= self._exp.update_values(snapshot.eph, snapshot.total_exp)
            if snapshot.t2l is not None:
                self._level.values[0].config(text=snapshot.t2l)

        if (self._gold_initialized, self._exp_initialized) != initialized_before:
            self._repack()
            self.update_idletasks()


def open_overlay() -> None:
    def create() -> None:
        if BossTimerOverlay.current is None:
            BossTimerOverlay.current = BossTimerOverlay(get_root())

    # Creation is serialized on the UI thread, so concurrent requests can't create two overlays.
    call_on_ui_thread(create)


def request_close() -> None:
    def close() -> None:
        if (overlay := BossTimerOverlay.current) is not None:
            overlay.destroy()

    call_on_ui_thread(close)


def is_open() -> bool:
    return BossTimerOverlay.current is not None
