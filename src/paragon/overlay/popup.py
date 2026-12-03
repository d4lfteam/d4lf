import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop import is_alive, is_descendant
from src.paragon.overlay.contracts import ParagonOverlayContract
from src.paragon.overlay.helpers import measure_build_popup_width
from src.paragon.overlay.theme import CARD_BG, GOLD, TEXT

if TYPE_CHECKING:
    from collections.abc import Callable


class OverlayPopupMixin(ParagonOverlayContract):
    def _arm_popup_events(
        self, click_attr: str, escape_attr: str, popup: tk.Misc, btn: tk.Button, close: Callable[[], None]
    ) -> None:
        def arm() -> None:
            if not getattr(self, click_attr):
                bid = self.bind("<Button-1>", lambda e: self._handle_global_click(e, popup, btn, close), add="+")
                setattr(self, click_attr, bid)
            if not getattr(self, escape_attr):
                setattr(self, escape_attr, self.bind("<Escape>", lambda _e: close(), add="+"))

        self.after_idle(arm)

    def _disarm_popup_events(self, click_attr: str, escape_attr: str) -> None:
        for attr, evt in ((click_attr, "<Button-1>"), (escape_attr, "<Escape>")):
            if bid := getattr(self, attr):
                self.unbind(evt, bid)
                setattr(self, attr, None)

    def _handle_global_click(self, e: tk.Event, popup: tk.Misc, btn: tk.Button, close: Callable[[], None]) -> None:
        if not is_alive(popup, mapped=True):
            return
        w = self.winfo_containing(e.x_root, e.y_root)
        if w is None or (w is not btn and not is_descendant(w, popup)):
            close()

    def _close_build_dropdown(self) -> None:
        if self._build_popup is not None:
            self._build_popup.destroy()
            self._build_popup = None
        self.btn_build_menu.config(fg=TEXT)
        self._disarm_popup_events("_build_popup_bind_id", "_build_popup_escape_bind_id")

    def _close_settings_dropdown(self) -> None:
        self._settings_popup.place_forget()
        self.btn_settings.config(fg=TEXT)
        self._disarm_popup_events("_settings_popup_bind_id", "_settings_popup_escape_bind_id")

    def _show_settings_dropdown(self) -> None:
        self._close_build_dropdown()
        popup = self._settings_popup
        if is_alive(popup, mapped=True):
            self._close_settings_dropdown()
            return

        self._settings_popup_refresh()

        # Measure off-screen to avoid showing an intermediate popup size.
        popup.place(x=-9999, y=-9999)
        self.update_idletasks()
        popup.update_idletasks()
        s = self._cfg.ui_scale
        pw = min(max(1, popup.winfo_reqwidth()), max(1, self.winfo_width() - int(8 * s)))
        ph = popup.winfo_reqheight()

        btn = self.btn_settings
        x = btn.winfo_rootx() - self.winfo_rootx()
        y = btn.winfo_rooty() - self.winfo_rooty() + btn.winfo_height() + int(4 * s)
        if x + pw > self.winfo_width():
            x = max(0, self.winfo_width() - pw - int(4 * s))
        if y + ph > self.winfo_height():
            y = max(0, btn.winfo_rooty() - self.winfo_rooty() - ph - int(4 * s))

        popup.place(x=x, y=y, width=pw)
        popup.lift()
        btn.config(fg=GOLD)
        self._arm_popup_events(
            "_settings_popup_bind_id", "_settings_popup_escape_bind_id", popup, btn, self._close_settings_dropdown
        )

    def _show_build_menu(self) -> None:
        self._close_settings_dropdown()
        if self._build_popup is not None:
            self._close_build_dropdown()
            return

        # The builds menu needs a Toplevel because it can be wider than the overlay.
        c = self._accent_frame_color()
        popup = tk.Toplevel(self)
        popup.withdraw()
        popup.configure(
            background=CARD_BG,
            bd=0,
            highlightthickness=self._accent_frame_thickness(),
            highlightbackground=c,
            highlightcolor=c,
        )
        popup.overrideredirect(boolean=True)
        popup.attributes("-topmost", 1)
        popup.transient(self)
        popup.resizable(width=False, height=False)
        popup.bind("<Escape>", lambda _e: self._close_build_dropdown())
        self._build_popup = popup
        self._build_build_popup(popup)

        popup.update_idletasks()
        s = self._cfg.ui_scale
        margin = int(8 * s)
        popup_width = max(popup.winfo_reqwidth(), measure_build_popup_width(popup, s))
        vx, vy, vw, vh = self.winfo_vrootx(), self.winfo_vrooty(), self.winfo_vrootwidth(), self.winfo_vrootheight()
        pw = min(popup_width, max(1, vw - (margin * 2)))
        ph = popup.winfo_reqheight()

        btn = self.btn_build_menu
        x = max(vx + margin, min(btn.winfo_rootx(), (vx + vw) - pw - margin))
        y = btn.winfo_rooty() + btn.winfo_height() + int(4 * s)
        if y + ph > vy + vh - margin:
            y = max(vy + margin, btn.winfo_rooty() - ph - int(4 * s))

        popup.geometry(f"{pw}x{ph}+{x}+{y}")
        popup.deiconify()
        popup.lift()
        popup.focus_force()
        btn.config(fg=GOLD)
        # Escape bindings are needed on both windows because either can have focus.
        self._arm_popup_events(
            "_build_popup_bind_id", "_build_popup_escape_bind_id", popup, btn, self._close_build_dropdown
        )
