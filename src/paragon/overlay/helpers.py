import ctypes
import tkinter as tk
from typing import TYPE_CHECKING

from src.paragon.overlay.theme import CARD_BG, GOLD, SELECT_BG, TEXT

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.paragon.overlay.contracts import TkOption

TK_BASELINE_SCALING = 96 / 72


def tk_btn(parent: tk.Misc, text: str = "", cmd: Callable[[], None] | None = None, **kw: TkOption) -> tk.Button:
    opts = {
        "bg": CARD_BG,
        "fg": TEXT,
        "activebackground": SELECT_BG,
        "activeforeground": GOLD,
        "bd": 0,
        "highlightthickness": 0,
    }
    opts.update(kw)
    button = tk.Button(parent, cnf=opts, text=text)
    if cmd is not None:
        button.configure(command=cmd)
    return button


def tk_lbl(parent: tk.Misc, text: str = "", **kw: TkOption) -> tk.Label:
    opts = {"bg": CARD_BG, "fg": TEXT}
    opts.update(kw)
    return tk.Label(parent, cnf=opts, text=text)


def dpi_scale_for_widget(widget: tk.Misc) -> float:
    return int(ctypes.windll.user32.GetDpiForWindow(widget.winfo_id())) / 96


def measure_build_popup_width(popup: tk.Misc, scale: float) -> int:
    # Width requests from the embedded frame can be constrained before the popup is sized.
    text_width = 0
    scrollbar_width = 0
    stack: list[tk.Misc] = [popup]

    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())

        if isinstance(widget, tk.Scrollbar):
            scrollbar_width = max(scrollbar_width, widget.winfo_reqwidth())
            continue
        if not isinstance(widget, tk.Button | tk.Label) or not (text := widget.cget("text")):
            continue

        measured = int(widget.tk.call("font", "measure", widget.cget("font"), text))
        padx = int(widget.cget("padx"))
        border = int(widget.cget("bd")) + int(widget.cget("highlightthickness"))

        # Allow for bold glyphs that extend past their measured width.
        text_width = max(text_width, measured + (padx * 2) + (border * 2) + int(18 * scale))

    outer_padding = int(24 * scale)
    scrollbar_gap = int(8 * scale) if scrollbar_width else 0
    return max(1, text_width + outer_padding + scrollbar_width + scrollbar_gap)
