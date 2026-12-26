import tkinter as tk
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING
from unittest.mock import patch

import numpy as np

from src.automation import WindowSpec
from src.item import FilterResult, Item, MatchedFilter
from src.loot.fast import FastVisionMode
from src.loot.highlighting.overlay import HighlightingVisionMode
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.overlay.settings import InfoSettings
from src.overlay.widget import timers
from src.paragon.overlay.contracts import OverlayConfig
from src.paragon.overlay.grid import OverlayGridMixin
from src.paragon.transform import NODES_LEN
from src.perception import LocatedMarker, LocatorResult
from src.profiles import ParagonBoardModel
from src.tools.replay.common import game_resolution

if TYPE_CHECKING:
    from src.tools.benchmark import Timings


def replay_overlays(rounds: int, times: Timings) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        with game_resolution("3840x2160"):
            window = tk.Toplevel(root)
            window.withdraw()
            canvas = tk.Canvas(window)
            canvas.pack()
            fast = FastVisionMode(window, canvas)
            centers = np.array([[0, 0]])
            highlight = HighlightingVisionMode(window, canvas, 4, (0, 0), centers, centers)
            item = Item(name="helm")
            highlight.current_item = item
            result = FilterResult(keep=True, matched=[MatchedFilter("Build")])
            command = RenderCommand(
                item,
                (100, 100, 500, 900),
                FilterEvaluation(FilterOutcome.MATCH, result),
                LocatorResult([LocatedMarker("affix", 0, (30, 40), 0.99)], reliable=True),
            )
            board = HiddenBoard(root)
            replay_timers(root, rounds, times)
            for iteration in range(rounds + 1):
                sample = times if iteration else type(times)()
                sample.measure(
                    "fast_draw", lambda: fast.draw(("text", [("Build", "#23fc5d"), ("  - maximum_life", "#ffffff")]))
                )
                sample.measure("paragon_draw", board.redraw)
                sample.measure("highlight_draw", partial(highlight.draw, command))
                if fast.textbox is None or not canvas.find_all():
                    msg = "Missing overlay widgets"
                    raise ValueError(msg)
    finally:
        root.destroy()


class HiddenBoard(OverlayGridMixin):
    def __init__(self, root: tk.Tk) -> None:
        super().__init__(root)
        self.withdraw()
        self.canvas = tk.Canvas(self)
        self._cfg = OverlayConfig()
        self.grid_x = self.grid_y = 24
        self.selected_board_idx = 0
        self.boards = [
            ParagonBoardModel.model_validate({"Name": "Build", "Nodes": [i % 7 == 0 for i in range(NODES_LEN)]})
        ]

    def _accent_frame_color(self) -> str:
        return "#23fc5d"

    def _apply_accent_frames(self) -> None:
        pass

    def _grid_frame_thickness(self) -> int:
        return 2


class HiddenTimers(timers._OverlayTimers):
    wb_timer: tk.Label
    legion_timer: tk.Label
    ht_timer: tk.Label
    next_scan_value_label: tk.Label


def replay_timers(root: tk.Tk, rounds: int, times: Timings) -> None:
    panel = HiddenTimers(root)
    panel.withdraw()
    panel.settings = InfoSettings(check_exp_on_inventory_open=False)
    panel._is_dragging = False
    panel._settings_popup = None
    panel._win_spec = WindowSpec("Diablo IV")
    panel._flash_toggle = False
    panel.synced_wb = panel.synced_legion = None
    panel.synced_helltide = datetime(2024, 1, 1, tzinfo=UTC)
    panel.wb_timer = tk.Label(panel)
    panel.legion_timer = tk.Label(panel)
    panel.ht_timer = tk.Label(panel)
    panel.next_scan_value_label = tk.Label(panel)
    with (
        patch.object(timers, "load_info_settings", lambda: panel.settings),
        patch.object(timers, "is_self_foreground", lambda: False),
        patch.object(timers, "is_window_foreground", lambda _: True),
        patch.object(panel, "deiconify", lambda: None),
    ):
        for iteration in range(rounds + 1):
            sample = times if iteration else type(times)()
            sample.measure("event_timers", panel._update_timers)
            panel.after_cancel(panel._timer_id)
