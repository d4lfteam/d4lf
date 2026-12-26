import tkinter as tk
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING
from unittest.mock import patch

import numpy as np
from PyQt6 import sip
from PyQt6.QtWidgets import QApplication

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
from src.profiles import ParagonBoardModel, ProfileDocumentStore
from src.profiles.affix import AffixesTab, AffixGroupEditor
from src.profiles.pool_controls import AffixWidget
from src.settings import BASE_DIR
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
                previous_x = board.grid_x
                sample.measure("paragon_nudge", partial(board._move_grid, 1, 0))
                if board.saved_x != previous_x + 1:
                    msg = "Paragon grid did not move"
                    raise ValueError(msg)
                sample.measure("highlight_draw", partial(highlight.draw, command))
                if fast.textbox is None or not canvas.find_all():
                    msg = "Missing overlay widgets"
                    raise ValueError(msg)
    finally:
        root.destroy()
    replay_editor(rounds, times)


def replay_editor(rounds: int, times: Timings) -> None:
    app = QApplication.instance() or QApplication([])
    data = BASE_DIR / "tests/assets/benchmark"
    base = ProfileDocumentStore(data, full_dump=False).load(data / "profile.yaml").profile.affixes[0]
    groups = [type(base)(root={f"Armor {i}": base.root["Armor"].model_copy(deep=True)}) for i in range(24)]

    def open_groups() -> AffixesTab:
        tabs = AffixesTab(groups.copy())
        tabs.load()
        app.processEvents()
        return tabs

    widget = AffixWidget(base.root["Armor"].affix_pool[0].count[0].model_copy(deep=True))
    name = widget.affix.name
    label = widget.name_combo.currentText()
    prefixes = [label[:i] for i in range(1, len(label) + 1)]

    def edit() -> None:
        for prefix in prefixes:
            widget.name_combo.setEditText(prefix)

    for iteration in range(rounds + 1):
        sample = times if iteration else type(times)()
        tabs = sample.measure("affixes_open", open_groups)
        sample.measure("affix_edit", edit)
        tabs.tab_widget.setCurrentIndex(len(groups) - 1)
        page = tabs.tab_widget.currentWidget()
        if not isinstance(page, AffixGroupEditor) or page.item_name != "Armor 23" or widget.affix.name != name:
            msg = "Unexpected affix group or edited name"
            raise ValueError(msg)
        sip.delete(tabs)
    sip.delete(widget)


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

    def _persist_state(self) -> None:
        self.saved_x = self.grid_x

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
    panel._scan_revision = timers.scan_revision()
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
        patch.object(timers, "load_info_settings", return_value=panel.settings) as reload_settings,
        patch.object(timers, "is_self_foreground", lambda: False),
        patch.object(timers, "is_window_foreground", lambda _: True),
        patch.object(panel, "deiconify", lambda: None),
    ):
        for iteration in range(rounds + 1):
            sample = times if iteration else type(times)()
            sample.measure("event_timers", panel._update_timers)
            panel.after_cancel(panel._timer_id)
        reload_settings.assert_not_called()
