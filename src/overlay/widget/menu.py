import tkinter as tk
from typing import TYPE_CHECKING, Protocol

from src.loot import get_filter_colors
from src.overlay.widget.shared import ACCENT, ACTIVE_GREEN, CARD_BG, MUTED, TEXT, BossTimerContract, create_popup

if TYPE_CHECKING:
    from collections.abc import Callable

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


class _ContextMenuEvent(Protocol):
    x_root: int
    y_root: int


class _OverlayMenu(BossTimerContract):
    def _show_context_menu(self, event: _ContextMenuEvent | None) -> None:
        """Create and display a persistent settings popup."""
        self._destroy_settings_popup()
        if event:
            self._last_menu_pos = (event.x_root, event.y_root)
        popup = create_popup(self)
        self._settings_popup = popup

        def close_after(action: Callable[[], None]) -> Callable[[tk.Button], None]:
            def run(_btn: tk.Button) -> None:
                action()
                self._destroy_settings_popup()
                self._close_all_submenus()

            return run

        def reopen_after(action: Callable[[], None]) -> Callable[[tk.Button], None]:
            def run(_btn: tk.Button) -> None:
                action()
                self._destroy_settings_popup()
                self._show_context_menu(event=None)

            return run

        # Header
        header = tk.Label(popup, text="SETTINGS", bg=ACCENT, fg=CARD_BG, font=self._bold_font)
        header.pack(fill="x")
        # Visibility Section
        self._create_toggle_btn(popup, "World Boss", "show_wb")
        self._create_toggle_btn(popup, "Legion", "show_legion")
        self._create_toggle_btn(popup, "Helltide", "show_ht")

        tk.Frame(popup, height=1, bg=ACCENT).pack(fill="x", pady=2)

        # Gold Stats Submenu (Cascading)
        def build_gold_submenu_content(submenu_frame: tk.Misc) -> None:
            def update_dependent_widgets() -> None:
                is_tracking = self.settings.capture_gold_stats
                show_gph = bool(self.settings.show_gph)
                show_total_gold = bool(self.settings.show_total_gold)
                state = tk.NORMAL if is_tracking else tk.DISABLED
                btn_gph.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_gph) else MUTED)
                btn_gained.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_total_gold) else MUTED)

            self._create_toggle_btn(
                submenu_frame, "Track Gold", "capture_gold_stats", callback=update_dependent_widgets
            )

            tk.Frame(submenu_frame, height=1, bg=ACCENT).pack(fill="x", pady=2)

            btn_gph = self._create_toggle_btn(submenu_frame, "Show Gold Per Hour", "show_gph")
            btn_gained = self._create_toggle_btn(submenu_frame, "Show Gold Gained", "show_total_gold")

            update_dependent_widgets()

        self._create_submenu_button(popup, "Gold Config", "gold_stats_submenu", build_gold_submenu_content)

        # Exp Config Submenu (Cascading)
        def build_exp_submenu_content(submenu_frame: tk.Misc) -> None:
            def update_dependent_widgets() -> None:
                is_tracking = self.settings.capture_exp_stats
                show_eph = bool(self.settings.show_eph)
                show_total_exp = bool(self.settings.show_total_exp)
                show_t2l = bool(self.settings.show_t2l)
                show_next_scan = bool(self.settings.show_next_scan)
                state = tk.NORMAL if is_tracking else tk.DISABLED
                check_exp_on_inventory_open = self.settings.check_exp_on_inventory_open

                btn_eph.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_eph) else MUTED)
                btn_gained.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_total_exp) else MUTED)
                btn_t2l.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_t2l) else MUTED)
                btn_next.config(state=state, fg=ACTIVE_GREEN if (is_tracking and show_next_scan) else MUTED)
                btn_inv.config(state=state, fg=ACTIVE_GREEN if (is_tracking and check_exp_on_inventory_open) else MUTED)

                btn_age.config(state=state, fg=TEXT if is_tracking else MUTED)
                btn_pick.config(state=state, fg=TEXT if is_tracking else MUTED)
                btn_reset_pos.config(state=state, fg=TEXT if is_tracking else MUTED)

                if self.settings.exp_bar_pos is None:
                    btn_reset_pos.pack_forget()
                else:
                    btn_reset_pos.pack(fill="x")

            self._create_toggle_btn(submenu_frame, "Track Exp", "capture_exp_stats", callback=update_dependent_widgets)

            tk.Frame(submenu_frame, height=1, bg=ACCENT).pack(fill="x", pady=2)

            btn_eph = self._create_toggle_btn(submenu_frame, "Show EXP Per Hour", "show_eph")
            btn_gained = self._create_toggle_btn(submenu_frame, "Show EXP Gained", "show_total_exp")
            btn_t2l = self._create_toggle_btn(submenu_frame, "Show Time to Level", "show_t2l")
            btn_next = self._create_toggle_btn(submenu_frame, "Show Next Scan", "show_next_scan")

            tk.Frame(submenu_frame, height=1, bg=ACCENT).pack(fill="x", pady=2)

            btn_inv = self._create_config_toggle_btn(
                submenu_frame, "Auto-Capture Exp When Inventory Opened", "check_exp_on_inventory_open"
            )

            def build_exp_age_sub_submenu_content(sub_submenu_frame: tk.Misc) -> None:
                for label, val in [
                    ("Never", -1),
                    ("0m", 0),
                    ("3m", 3),
                    ("5m", 5),
                    ("10m", 10),
                    ("30m", 30),
                    ("60m", 60),
                ]:
                    self._create_radio_button(
                        sub_submenu_frame,
                        label,
                        self.settings.exp_age_before_refresh,
                        val,
                        lambda _: None,
                        config_key="exp_age_before_refresh",
                    )

            btn_age = self._create_submenu_button(
                submenu_frame, "EXP Capture Time", "exp_age_sub_submenu", build_exp_age_sub_submenu_content
            )

            tk.Frame(submenu_frame, height=1, bg=ACCENT).pack(fill="x", pady=2)

            btn_pick = self._create_button(
                submenu_frame, "Configure EXP Bar Position", TEXT, close_after(self._pick_exp_bar_pos)
            )
            btn_reset_pos = self._create_button(
                submenu_frame, "Reset EXP Bar Position", TEXT, close_after(self._reset_exp_bar_pos)
            )

            update_dependent_widgets()

        self._create_submenu_button(popup, "Exp Config", "exp_stats_submenu", build_exp_submenu_content)

        # Reset Stats Submenu (Cascading)
        def build_reset_submenu_content(submenu_frame: tk.Misc) -> None:
            self._create_button(submenu_frame, "Reset Gold", TEXT, lambda _btn: self._reset_gold_stats())
            self._create_button(submenu_frame, "Reset Exp", TEXT, lambda _btn: self._reset_exp_stats())

        self._create_submenu_button(popup, "Reset Stats", "reset_stats_submenu", build_reset_submenu_content)

        tk.Frame(popup, height=1, bg=ACCENT).pack(fill="x", pady=2)

        # UI Adjustments
        orientation_text = f"Orientation: {self.settings.orientation.title()}"
        self._create_button(popup, orientation_text, TEXT, reopen_after(self._toggle_orientation), bold=False)
        self._create_button(popup, "Increase Size (+)", TEXT, reopen_after(lambda: self._change_size(2)), bold=False)
        self._create_button(popup, "Decrease Size (-)", TEXT, reopen_after(lambda: self._change_size(-2)), bold=False)

        # Font Submenu
        def build_font_submenu_content(submenu_frame: tk.Misc) -> None:
            for font_name in FONT_CHOICES:
                self._create_radio_button(
                    submenu_frame, font_name, self.settings.font_family, font_name, self._change_font_family
                )

        self._create_submenu_button(popup, "Font", "font_submenu", build_font_submenu_content)

        tk.Frame(popup, height=1, bg=ACCENT).pack(fill="x", pady=2)

        # System Actions
        lock_fg = get_filter_colors().matched if self.settings.locked else TEXT
        self._create_button(popup, "Refresh Timers Now", TEXT, reopen_after(self._auto_sync), bold=False)
        self._create_button(popup, "Lock Position", lock_fg, reopen_after(self._toggle_lock), bold=False)
        self._create_button(popup, "Close Overlay", TEXT, lambda _btn: self._close_overlay(), bold=False)
        # Position the popup at the mouse click
        popup.geometry(f"+{self._last_menu_pos[0]}+{self._last_menu_pos[1]}")

        # Auto-close logic
        popup.bind("<FocusOut>", self._on_popup_focus_out)  # Use the family focus out handler
        popup.bind("<Escape>", lambda _: (popup.destroy(), self._close_all_submenus()))  # Escape still closes all
        popup.focus_set()
