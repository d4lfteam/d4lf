import tkinter as tk
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypedDict

from src.desktop import OverlayContract, OverlaySlot
from src.paragon.overlay.theme import PANEL_W

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.automation import WindowSpec
    from src.paragon.overlay.controller import ParagonOverlay
    from src.profiles import ParagonBoardModel

type TkOption = str | int | float | bool | tk.PhotoImage | tuple[str, int] | tuple[str, int, str]


PARAGON_SLOT: OverlaySlot[ParagonOverlay] = OverlaySlot()


class ParagonOverlayContract(OverlayContract):
    _build_popup_bind_id: str | None
    _build_popup_escape_bind_id: str | None
    _last_roi: tuple[int, int, int, int] | None
    _last_res: tuple[int, ...] | None
    _border_rect: tuple[int, int, int, int] | None
    _win_spec: WindowSpec
    _last_focus_time: float
    _dragging_grid: bool
    _settings_popup: tk.Frame
    _settings_popup_refresh: Callable[[], None]
    _build_popup: tk.Toplevel | None
    builds: list[BuildRow]
    boards: list[ParagonBoardModel]
    grid_x: int
    grid_y: int
    grid_x_collapsed: int
    grid_y_collapsed: int


class OverlaySettings(TypedDict, total=False):
    cell_size: int | None
    profile: str | None
    build_name: str | None
    build_idx: int | None
    board_idx: int | None
    grid_x: int | None
    grid_y: int | None
    is_collapsed: bool | None
    cell_size_collapsed: int | None
    grid_x_collapsed: int | None
    grid_y_collapsed: int | None
    grid_locked: bool | None
    gold_frames: bool | None


class BuildRow(TypedDict):
    name: str
    boards: list[ParagonBoardModel]
    profile: str


@dataclass(slots=True)
class OverlayConfig:
    cell_size: int = 24

    cell_size_collapsed: int = 16
    grid_x_collapsed_default: int = 600
    grid_y_collapsed_default: int = 300

    ui_scale: float = 1.0
    panel_w: int = PANEL_W
    poll_ms: int = 250
    window_alpha: float = 0.86

    is_collapsed: bool = False
    grid_locked: bool = False
    gold_frames: bool = False
