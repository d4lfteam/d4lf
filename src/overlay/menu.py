import logging
import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop.overlay import CARD_BG, GOLD, GREEN, MUTED, TEXT, create_popup
from src.loot import get_filter_colors
from src.perception import monitor_to_window

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.overlay.window import BossTimerOverlay

# Buttons that are only enabled while tracking, with the setting that colors them if they are toggles.
type Dependents = list[tuple[tk.Button, str | None]]

LOGGER = logging.getLogger(__name__)

EXP_CAPTURE_TIMES = {"Never": -1, "0m": 0, "3m": 3, "5m": 5, "10m": 10, "30m": 30, "60m": 60}
FONT_CHOICES = (
    "Arial",
    "Consolas",
    "Constantia",
    "Copperplate Gothic Bold",
    "Courier New",
    "Garamond",
    "Georgia",
    "Impact",
    "Palatino Linotype",
    "Segoe UI",
    "Tahoma",
    "Times New Roman",
    "Trebuchet MS",
    "Verdana",
)


def _separator(parent: tk.Misc) -> None:
    tk.Frame(parent, height=1, bg=GOLD).pack(fill="x", pady=2)


class SettingsMenu:
    def __init__(self, overlay: BossTimerOverlay, position: tuple[int, int]) -> None:
        self._overlay = overlay
        self._settings = settings = overlay.settings
        self._matched = get_filter_colors().matched
        self.popup = popup = create_popup(overlay)

        tk.Label(popup, text="SETTINGS", bg=GOLD, fg=CARD_BG, font=overlay.font).pack(fill="x")
        self._toggle(popup, "World Boss", "show_wb")
        self._toggle(popup, "Legion", "show_legion")
        self._toggle(popup, "Helltide", "show_ht")
        _separator(popup)
        self._submenu(popup, "Gold Config", self._build_gold)
        self._submenu(popup, "Exp Config", self._build_exp)
        self._submenu(popup, "Reset Stats", self._build_reset)
        _separator(popup)
        plain = (settings.font_family, settings.font_size)
        orientation = settings.orientation.title()
        self._button(popup, f"Orientation: {orientation}", self._reopen_after(self._toggle_orientation), font=plain)
        self._button(popup, "Increase Size (+)", self._reopen_after(lambda: self._change_size(2)), font=plain)
        self._button(popup, "Decrease Size (-)", self._reopen_after(lambda: self._change_size(-2)), font=plain)
        self._submenu(popup, "Font", self._build_fonts)
        _separator(popup)
        self._button(popup, "Refresh Timers Now", self._reopen_after(overlay.schedule.refresh), font=plain)
        lock_fg = self._matched if settings.locked else TEXT
        self._button(popup, "Lock Position", self._reopen_after(self._toggle_lock), font=plain, fg=lock_fg)
        self._button(popup, "Close Overlay", overlay.destroy, font=plain)
        self._show(popup, *position)

    def _show(self, popup: tk.Toplevel, x: int, y: int) -> None:
        popup.geometry(f"+{x}+{y}")
        # Tiny delay to allow the new focus widget to be determined by the system
        popup.bind("<FocusOut>", lambda _: self._overlay.after(100, self._overlay.check_menu_focus))
        popup.bind("<Escape>", lambda _: self._overlay.close_menu())
        popup.focus_set()

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        fg: str = TEXT,
        active_bg: str = GOLD,
        padx: int = 10,
        font: tuple[str, int] | None = None,
    ) -> tk.Button:
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=CARD_BG,
            fg=fg,
            font=font or self._overlay.font,
            activebackground=active_bg,
            activeforeground=CARD_BG,
            bd=0,
            padx=padx,
            pady=5,
            anchor="w",
        )
        button.pack(fill="x")
        return button

    def _toggle(
        self,
        parent: tk.Misc,
        text: str,
        attr: str,
        *,
        active_bg: str | None = None,
        on_change: Callable[[], None] = lambda: None,
    ) -> tk.Button:
        def click() -> None:
            enabled = not getattr(self._settings, attr)
            setattr(self._settings, attr, enabled)
            button.config(fg=self._matched if enabled else MUTED)
            on_change()
            self._overlay.apply_settings()

        fg = self._matched if getattr(self._settings, attr) else MUTED
        button = self._button(parent, text, click, fg=fg, active_bg=active_bg or self._matched)
        return button

    def _radio[V: (int, str)](self, parent: tk.Misc, text: str, attr: str, value: V) -> None:
        def select() -> None:
            setattr(self._settings, attr, value)
            self._overlay.apply_settings()

        selected = getattr(self._settings, attr) == value
        self._button(
            parent,
            f"{'●' if selected else ' '} {text}",
            self._reopen_after(select),
            fg=self._matched if selected else MUTED,
            padx=20,
        )

    def _submenu(self, parent: tk.Toplevel, text: str, build: Callable[[tk.Toplevel], None]) -> tk.Button:
        popup: tk.Toplevel | None = None

        def toggle() -> None:
            nonlocal popup
            was_open = popup is not None and popup.winfo_exists()
            for sibling in parent.winfo_children():
                if isinstance(sibling, tk.Toplevel):
                    sibling.destroy()
            if was_open:
                return

            popup = create_popup(parent)
            build(popup)
            popup.update_idletasks()
            x = button.winfo_rootx() + button.winfo_width() + 5
            if x + popup.winfo_reqwidth() > popup.winfo_screenwidth():
                x = button.winfo_rootx() - popup.winfo_reqwidth() - 5
            self._show(popup, x, button.winfo_rooty())
            popup.lift()

        button = self._button(parent, f"{text} ▶", toggle)
        return button

    def _close_after(self, action: Callable[[], None]) -> Callable[[], None]:
        def run() -> None:
            action()
            self._overlay.close_menu()

        return run

    def _reopen_after(self, action: Callable[[], None]) -> Callable[[], None]:
        # Rebuilding the menu updates its font, texts and radio buttons.
        def run() -> None:
            action()
            self._overlay.open_menu()

        return run

    def _toggle_orientation(self) -> None:
        self._settings.orientation = "vertical" if self._settings.orientation == "horizontal" else "horizontal"
        self._overlay.apply_settings()

    def _toggle_lock(self) -> None:
        self._settings.locked = not self._settings.locked
        self._overlay.apply_settings()

    def _change_size(self, delta: int) -> None:
        self._settings.font_size = max(8, min(48, self._settings.font_size + delta))
        self._overlay.apply_settings()

    def _build_gold(self, popup: tk.Toplevel) -> None:
        dependents: Dependents = []
        attr = "capture_gold_stats"
        self._toggle(popup, "Track Gold", attr, on_change=lambda: self._refresh(dependents, attr))
        _separator(popup)
        dependents.append((self._toggle(popup, "Show Gold Per Hour", "show_gph"), "show_gph"))
        dependents.append((self._toggle(popup, "Show Gold Gained", "show_total_gold"), "show_total_gold"))
        self._refresh(dependents, attr)

    def _build_exp(self, popup: tk.Toplevel) -> None:
        dependents: Dependents = []
        tracking_attr = "capture_exp_stats"
        self._toggle(popup, "Track Exp", tracking_attr, on_change=lambda: self._refresh(dependents, tracking_attr))
        _separator(popup)
        for text, attr in (
            ("Show EXP Per Hour", "show_eph"),
            ("Show EXP Gained", "show_total_exp"),
            ("Show Time to Level", "show_t2l"),
            ("Show Next Scan", "show_next_scan"),
        ):
            dependents.append((self._toggle(popup, text, attr), attr))
        _separator(popup)
        scan_attr = "check_exp_on_inventory_open"
        scan = self._toggle(popup, "Auto-Capture Exp When Inventory Opened", scan_attr, active_bg=GOLD)
        dependents.append((scan, scan_attr))
        dependents.append((self._submenu(popup, "EXP Capture Time", self._build_capture_times), None))
        _separator(popup)
        pick = self._button(popup, "Configure EXP Bar Position", self._close_after(self._pick_exp_bar_pos))
        dependents.append((pick, None))
        if self._settings.exp_bar_pos is not None:
            reset = self._button(popup, "Reset EXP Bar Position", self._close_after(self._reset_exp_bar_pos))
            dependents.append((reset, None))
        self._refresh(dependents, tracking_attr)

    def _refresh(self, dependents: Dependents, tracking_attr: str) -> None:
        tracking = getattr(self._settings, tracking_attr)
        for button, attr in dependents:
            enabled_fg = TEXT if attr is None else GREEN if getattr(self._settings, attr) else MUTED
            button.config(state=tk.NORMAL if tracking else tk.DISABLED, fg=enabled_fg if tracking else MUTED)

    def _build_capture_times(self, popup: tk.Toplevel) -> None:
        for text, minutes in EXP_CAPTURE_TIMES.items():
            self._radio(popup, text, "exp_age_before_refresh", minutes)

    def _build_reset(self, popup: tk.Toplevel) -> None:
        self._button(popup, "Reset Gold", self._overlay.reset_gold)
        self._button(popup, "Reset Exp", self._overlay.reset_exp)

    def _build_fonts(self, popup: tk.Toplevel) -> None:
        for font in FONT_CHOICES:
            self._radio(popup, font, "font_family", font)

    def _reset_exp_bar_pos(self) -> None:
        self._settings.exp_bar_pos = None
        self._overlay.apply_settings()
        LOGGER.info("Experience bar position reset to default calculation")

    def _pick_exp_bar_pos(self) -> None:
        picker = tk.Toplevel(self._overlay)
        picker.attributes("-fullscreen", 1)
        picker.attributes("-alpha", 0.5)
        picker.attributes("-topmost", 1)
        picker.config(bg="black", cursor="cross")

        canvas = tk.Canvas(picker, bg="black", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_text(
            picker.winfo_screenwidth() // 2,
            picker.winfo_screenheight() // 2,
            text="DRAG ACROSS YOUR EXPERIENCE BAR\n(Escape to cancel)",
            font=(self._settings.font_family, 20, "bold"),
            fill=GREEN,
        )

        def on_press(start: tk.Event) -> None:
            line = canvas.create_line(start.x, start.y, start.x, start.y, fill=GREEN, width=3)

            def on_release(end: tk.Event) -> None:
                x1, y1 = monitor_to_window((start.x_root, start.y_root))
                x2, y2 = monitor_to_window((end.x_root, end.y_root))
                self._settings.exp_bar_pos = position = (int(x1), int(y1), int(x2), int(y2))
                self._overlay.apply_settings()
                picker.destroy()
                LOGGER.info(f"Custom EXP bar selection set to {position}")

            picker.bind("<B1-Motion>", lambda event: canvas.coords(line, start.x, start.y, event.x, event.y))
            picker.bind("<ButtonRelease-1>", on_release)

        picker.bind("<Button-1>", on_press)
        picker.bind("<Escape>", lambda _: picker.destroy())
