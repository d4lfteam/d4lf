import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop.overlay import TRANSPARENT_KEY
from src.paragon.transform import GRID

if TYPE_CHECKING:
    from src.paragon.overlay.data import OverlaySettings

GRID_COLOR = "#3f3f3f"


class ParagonGrid(tk.Canvas):
    def __init__(self, parent: tk.Misc, settings: OverlaySettings, frame_width: int) -> None:
        super().__init__(parent, highlightthickness=0, bg=TRANSPARENT_KEY)
        self._settings = settings
        self._frame_width = frame_width
        self._drag_offset: tuple[int, int] | None = None
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._stop_drag)

    @property
    def dragging(self) -> bool:
        return self._drag_offset is not None

    def _frame_bounds(self) -> tuple[int, int, int, int]:
        view = self._settings.view
        border = max(2, self._frame_width)
        size = GRID * view.cell_size + border
        return view.x - border, view.y - border, view.x + size, view.y + size

    def redraw(self, nodes: list[bool], color: str) -> None:
        self.delete("all")
        view = self._settings.view
        cell, left, top = view.cell_size, view.x, view.y
        right, bottom = left + GRID * cell, top + GRID * cell
        self.create_rectangle(*self._frame_bounds(), outline=color, width=self._frame_width)
        for offset in range(0, GRID * cell + 1, cell):
            self.create_line(left, top + offset, right, top + offset, fill=GRID_COLOR, width=1)
            self.create_line(left + offset, top, left + offset, bottom, fill=GRID_COLOR, width=1)

        inset, outline = max(2, cell // 4), max(2, cell // 10)
        for index, active in enumerate(nodes):
            if active:
                row, column = divmod(index, GRID)
                x, y = left + column * cell, top + row * cell
                self.create_rectangle(
                    x + inset,
                    y + inset,
                    x + cell - inset,
                    y + cell - inset,
                    fill=TRANSPARENT_KEY,
                    outline=color,
                    width=outline,
                )

    def shift(self, dx: int, dy: int) -> None:
        self._settings.view.x += dx
        self._settings.view.y += dy
        self.move("all", dx, dy)

    def _start_drag(self, event: tk.Event) -> None:
        self.winfo_toplevel().focus_set()
        if self._settings.grid_locked:
            return
        left, top, right, bottom = self._frame_bounds()
        grab = max(12, self._frame_width * 2 + 2)
        near_frame = left - grab <= event.x <= right + grab and top - grab <= event.y <= bottom + grab
        inside = left + grab < event.x < right - grab and top + grab < event.y < bottom - grab
        if near_frame and not inside:
            self._drag_offset = (event.x_root - self._settings.view.x, event.y_root - self._settings.view.y)

    def _drag(self, event: tk.Event) -> None:
        if self._drag_offset is not None:
            view = self._settings.view
            self.shift(event.x_root - self._drag_offset[0] - view.x, event.y_root - self._drag_offset[1] - view.y)

    def _stop_drag(self, _: tk.Event) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self._settings.save()
