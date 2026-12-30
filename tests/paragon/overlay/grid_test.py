import tkinter as tk
from typing import TYPE_CHECKING

import pytest

from src.paragon import NODES_LEN
from src.paragon.overlay.data import OverlaySettings, compact_view, full_view
from src.paragon.overlay.grid import ParagonGrid

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def grid(tk_root: tk.Tk, settings_path: Path) -> ParagonGrid:
    grid = ParagonGrid(tk.Toplevel(tk_root), OverlaySettings(full_view(50, 60, 1), compact_view(1)), frame_width=6)
    grid.redraw([index in {0, 22} for index in range(NODES_LEN)], "#123456")
    # Tk drops pointer events for unmapped widgets.
    grid.config(width=600, height=600)
    grid.pack()
    grid.update()
    return grid


def _drag(grid: ParagonGrid, x: int, y: int) -> None:
    grid.event_generate("<ButtonPress-1>", x=x, y=y, rootx=x, rooty=y)
    grid.event_generate("<B1-Motion>", x=x + 5, y=y - 3, rootx=x + 5, rooty=y - 3)
    grid.event_generate("<B1-Motion>", x=x + 7, y=y - 1, rootx=x + 7, rooty=y - 1)
    grid.event_generate("<ButtonRelease-1>")


def test_redraw_outlines_active_nodes(grid: ParagonGrid) -> None:
    corners = [grid.coords(item) for item in grid.find_all()]
    # Lines have a constant coordinate; the frame and nodes do not.
    frame, *nodes = [box for box in corners if box[0] != box[2] and box[1] != box[3]]

    assert frame == [44, 54, 560, 570]
    assert nodes == [[56, 66, 68, 78], [80, 90, 92, 102]]


@pytest.mark.parametrize(("x", "y"), [(44, 300), (560, 570), (57, 200), (32, 42)])
def test_dragging_the_frame_moves_and_saves_the_grid(grid: ParagonGrid, settings_path: Path, x: int, y: int) -> None:
    _drag(grid, x, y)

    assert grid.coords(grid.find_all()[0]) == [51, 53, 567, 569]
    assert (grid._settings.full.x, grid._settings.full.y) == (57, 59)
    assert not grid.dragging
    assert settings_path.exists()


@pytest.mark.parametrize(("x", "y", "locked"), [(300, 300, False), (10, 300, False), (44, 300, True)])
def test_drag_ignores_the_inside_the_outside_and_a_locked_grid(
    grid: ParagonGrid, settings_path: Path, x: int, y: int, locked: bool
) -> None:
    grid._settings.grid_locked = locked
    _drag(grid, x, y)

    assert (grid._settings.full.x, grid._settings.full.y) == (50, 60)
    assert not settings_path.exists()
