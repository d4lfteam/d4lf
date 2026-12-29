import tkinter as tk
from itertools import groupby
from typing import TYPE_CHECKING

from src.desktop.overlay import CARD_BG, GOLD, MUTED, TEXT, create_popup
from src.paragon.overlay.widgets import SELECT_BG, TkOption, create_button, create_label, create_scroll_area
from src.settings import BASE_DIR

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.paragon.overlay.window import ParagonOverlay

HINTS = """\
• Drag frame to move grid
• D-Pad ↑ ↓ ← → moves grid per click
• Use - + buttons to zoom
• Use ★ to make all frames golden
• Use ↺ to reset to default size/position
• Use 🔓 to unlock/lock grid"""


class SettingsPanel(tk.Frame):
    def __init__(self, overlay: ParagonOverlay) -> None:
        self._scale = scale = overlay.scale
        px, font = scale.px, scale.font
        accent = overlay.accent
        super().__init__(
            overlay, bg=CARD_BG, highlightthickness=scale.border(1), highlightbackground=accent, highlightcolor=accent
        )
        self._settings = overlay.settings
        self._content = content = tk.Frame(self, bg=CARD_BG, padx=px(14), pady=px(10))
        content.pack(fill="both", expand=True)

        locked = tk.PhotoImage(master=self, file=BASE_DIR / "assets/paragon/grid-locked.png")
        unlocked = tk.PhotoImage(master=self, file=BASE_DIR / "assets/paragon/grid-unlocked.png")
        factor = max(1, round(locked.width() / (max(12, px(14)) + 2)))
        self._lock_images = {True: locked.subsample(factor), False: unlocked.subsample(factor)}

        icon = font(13, "bold")
        self._lock = self._row(overlay.toggle_grid_lock, image=self._lock_images[False])
        self._gold = self._row(overlay.toggle_gold_frames, "★", font=icon)
        self._row(overlay.reload_profiles, "↻", font=icon)[1].config(text="Reload profiles")
        self._row(overlay.reset_grid, "↺", font=icon)[1].config(text="Reset grid defaults")
        self._separator(6)

        zoom_row = tk.Frame(content, bg=CARD_BG)
        zoom_row.pack(fill="x", pady=px(3))
        zoom: dict[str, TkOption] = {"font": font(15, "bold"), "padx": px(8), "pady": px(2)}
        zoom_out = self._button(zoom_row, "-", lambda: overlay.zoom_grid(-1), **zoom)
        self._cell_size = create_label(zoom_row, font=font(10, "bold"), width=5, anchor="center")
        zoom_in = self._button(zoom_row, "+", lambda: overlay.zoom_grid(1), **zoom)
        zoom_label = create_label(zoom_row, "Grid Zoom", fg=MUTED, font=font(10))
        for widget in (zoom_out, self._cell_size, zoom_in):
            widget.pack(side="left")
        zoom_label.pack(side="left", padx=(px(8), 0))
        self._separator(4)

        move_row = tk.Frame(content, bg=CARD_BG)
        move_row.pack(anchor="w", pady=px(2))
        pad = tk.Frame(move_row, bg=CARD_BG)
        pad.pack(side="left")
        pad.columnconfigure(1, minsize=px(30))
        self._grid_buttons = [zoom_out, zoom_in]
        for text, dx, dy in (("↑", 0, -1), ("←", -1, 0), ("→", 1, 0), ("↓", 0, 1)):
            arrow = self._button(
                pad, text, lambda dx=dx, dy=dy: overlay.move_grid(dx, dy), font=icon, width=2, pady=px(2)
            )
            arrow.grid(row=dy + 1, column=dx + 1 if dx else 0, columnspan=1 if dx else 3, padx=1, pady=1)
            self._grid_buttons.append(arrow)
        create_label(move_row, "Move\nGrid", fg=MUTED, font=font(10)).pack(side="left", padx=(px(8), 0))
        self._separator(6)
        create_label(content, HINTS, fg=MUTED, font=font(10), padx=px(4), pady=px(6)).pack(fill="x")

    def _button(self, parent: tk.Misc, text: str, action: Callable[[], None], **options: TkOption) -> tk.Button:
        def run() -> None:
            action()
            self._refresh()

        return create_button(parent, text, run, **options)

    def _row(self, action: Callable[[], None], text: str = "", **options: TkOption) -> tuple[tk.Button, tk.Label]:
        px = self._scale.px
        row = tk.Frame(self._content, bg=CARD_BG)
        row.pack(fill="x", pady=px(3))
        button = self._button(row, text, action, padx=px(6), pady=px(4), **options)
        button.pack(side="left")
        label = create_label(row, font=self._scale.font(10))
        label.pack(side="left", padx=(px(8), px(24)))
        return button, label

    def _separator(self, pady: int) -> None:
        tk.Frame(self._content, bg=MUTED, height=1).pack(fill="x", pady=self._scale.px(pady))

    def _refresh(self) -> None:
        locked, gold = self._settings.grid_locked, self._settings.gold_frames
        lock_button, lock_label = self._lock
        lock_button.config(image=self._lock_images[locked])
        lock_label.config(text="Grid locked" if locked else "Grid unlocked", fg=GOLD if locked else TEXT)
        gold_button, gold_label = self._gold
        gold_button.config(fg=GOLD if gold else TEXT)
        gold_label.config(text=f"Golden frames ({'on' if gold else 'off'})", fg=GOLD if gold else TEXT)
        grid_fg = MUTED if locked else TEXT
        for button in self._grid_buttons:
            button.config(state=tk.DISABLED if locked else tk.NORMAL, fg=grid_fg)
        self._cell_size.config(text=f"{self._settings.view.cell_size}px", fg=grid_fg)

    def show_below(self, button: tk.Button) -> None:
        self._refresh()
        self.update_idletasks()
        window, gap = self.master, self._scale.px(4)
        width = min(self.winfo_reqwidth(), window.winfo_width() - self._scale.px(8))
        height = self.winfo_reqheight()
        x = button.winfo_rootx() - window.winfo_rootx()
        y = button.winfo_rooty() - window.winfo_rooty()
        below = y + button.winfo_height() + gap
        if x + width > window.winfo_width():
            x = max(0, window.winfo_width() - width - gap)
        self.place(x=x, y=below if below + height <= window.winfo_height() else max(0, y - height - gap), width=width)
        self.lift()


def open_build_menu(overlay: ParagonOverlay, button: tk.Button) -> tk.Toplevel:
    px, font = overlay.scale.px, overlay.scale.font
    # The builds menu needs a Toplevel because it can be wider than the overlay.
    popup = create_popup(overlay, overlay.accent, overlay.scale.border(1))
    popup.withdraw()
    popup.configure(highlightcolor=overlay.accent)
    popup.transient(overlay)
    popup.bind("<Escape>", lambda _: overlay.close_menus())

    frame = tk.Frame(popup, bg=CARD_BG, padx=px(12), pady=px(10))
    frame.pack(fill="both", expand=True)
    canvas, content = create_scroll_area(frame, CARD_BG)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar = tk.Scrollbar(frame, orient="vertical", command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)

    def select(build_idx: int) -> None:
        overlay.select_build(build_idx)
        overlay.close_menus()

    builds = sorted(enumerate(overlay.builds), key=lambda entry: entry[1].profile)
    several_profiles = builds[0][1].profile != builds[-1][1].profile
    for profile, group in groupby(builds, key=lambda entry: entry[1].profile):
        if several_profiles:
            header = create_label(content, profile, fg=MUTED, font=font(12, "bold"), padx=px(6), pady=px(6))
            header.pack(fill="x", pady=(px(4), px(2)))
        for idx, build in group:
            active = idx == overlay.settings.build_idx
            create_button(
                content,
                build.name,
                lambda idx=idx: select(idx),
                bg=SELECT_BG if active else CARD_BG,
                fg=GOLD if active else TEXT,
                anchor="w",
                padx=px(10),
                pady=px(6),
                font=font(12, "bold" if active else "normal"),
            ).pack(fill="x", pady=px(2))
        if several_profiles:
            tk.Frame(content, bg=MUTED, height=1).pack(fill="x", pady=px(6))

    popup.update_idletasks()
    canvas.configure(height=min(px(360), max(px(120), content.winfo_reqheight())))
    popup.update_idletasks()
    left, top = popup.winfo_vrootx(), popup.winfo_vrooty()
    screen_width, screen_height = popup.winfo_vrootwidth(), popup.winfo_vrootheight()
    margin, gap = px(8), px(4)
    # Allow for bold glyphs that extend past their measured width.
    content_width = content.winfo_reqwidth() + px(18) + px(24) + scrollbar.winfo_reqwidth() + px(8)
    width = min(max(popup.winfo_reqwidth(), content_width), screen_width - margin * 2)
    height = popup.winfo_reqheight()
    x = max(left + margin, min(button.winfo_rootx(), left + screen_width - width - margin))
    y = button.winfo_rooty() + button.winfo_height() + gap
    if y + height > top + screen_height - margin:
        y = max(top + margin, button.winfo_rooty() - height - gap)

    popup.geometry(f"{width}x{height}+{x}+{y}")
    popup.deiconify()
    popup.lift()
    popup.focus_force()
    return popup
