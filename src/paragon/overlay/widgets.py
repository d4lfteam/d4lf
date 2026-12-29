import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop.overlay import CARD_BG, GOLD, TEXT

if TYPE_CHECKING:
    from collections.abc import Callable

type TkOption = str | int | tk.PhotoImage | tuple[str, int, str]

SELECT_BG = "#1f1f1f"


class Scale:
    def __init__(self, factor: float) -> None:
        self.factor = factor

    def px(self, size: int) -> int:
        return int(size * self.factor)

    def border(self, width: int) -> int:
        return max(1, round(width * self.factor))

    def font(self, size: int, weight: str = "normal") -> tuple[str, int, str]:
        return "Segoe UI", self.px(size), weight


def create_button(parent: tk.Misc, text: str, command: Callable[[], None], **options: TkOption) -> tk.Button:
    defaults: dict[str, TkOption] = {
        "bg": CARD_BG,
        "fg": TEXT,
        "activebackground": SELECT_BG,
        "activeforeground": GOLD,
        "bd": 0,
        "highlightthickness": 0,
    }
    return tk.Button(parent, defaults | options, text=text, command=command)


def create_label(parent: tk.Misc, text: str = "", **options: TkOption) -> tk.Label:
    defaults: dict[str, TkOption] = {"bg": CARD_BG, "fg": TEXT, "anchor": "w", "justify": "left"}
    return tk.Label(parent, defaults | options, text=text)


def create_scroll_area(parent: tk.Misc, bg: str) -> tuple[tk.Canvas, tk.Frame]:
    canvas = tk.Canvas(parent, bg=bg, highlightthickness=0)
    content = tk.Frame(canvas, bg=bg)
    window = canvas.create_window((0, 0), window=content, anchor="nw")
    content.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
    return canvas, content
