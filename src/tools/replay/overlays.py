import tkinter as tk
from typing import TYPE_CHECKING
from unittest.mock import patch

from PyQt6 import sip
from PyQt6.QtWidgets import QApplication

from src.desktop import overlay
from src.item import FilterResult, Item, MatchedFilter
from src.loot.fast import FastVisionMode
from src.loot.highlighting.overlay import HighlightingVisionMode
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.overlay import window as info_window
from src.overlay.schedule import EventSchedule
from src.overlay.settings import InfoSettings
from src.paragon.overlay.data import OverlaySettings, compact_view, full_view
from src.paragon.overlay.grid import ParagonGrid
from src.paragon.transform import NODES_LEN
from src.perception import LocatedMarker, LocatorResult
from src.profiles import ProfileDocumentStore
from src.profiles.affix import AffixesTab, AffixGroupEditor
from src.profiles.pool_controls import AffixWidget
from src.settings import BASE_DIR
from src.tools.replay.common import game_resolution, reject

if TYPE_CHECKING:
    from src.tools.replay.common import Timings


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
            highlight = HighlightingVisionMode(window, canvas)
            item = Item(name="helm")
            highlight.current_item = item
            result = FilterResult(keep=True, matched=[MatchedFilter("Build")])
            command = RenderCommand(
                item,
                (100, 100, 500, 900),
                FilterEvaluation(FilterOutcome.MATCH, result),
                LocatorResult([LocatedMarker("affix", 0, (30, 40), 0.99)], reliable=True),
            )
            settings = OverlaySettings(full_view(24, 24, 1), compact_view(1))
            settings.full = full_view(24, 24, 1)
            settings.is_collapsed = False
            board = ParagonGrid(window, settings, frame_width=6)
            nodes = [i % 7 == 0 for i in range(NODES_LEN)]
            replay_timers(root, rounds, times)
            for sample in times.rounds(rounds):
                sample.measure(
                    "fast_draw", fast.draw, ("text", [("Build", "#23fc5d"), ("  - maximum_life", "#ffffff")])
                )
                sample.measure("paragon_draw", board.redraw, nodes, "#23fc5d")
                left = board.bbox("all")[0]
                sample.measure("paragon_nudge", board.shift, 1, 0)
                if board.bbox("all")[0] != left + 1:
                    reject("Paragon grid did not move")
                sample.measure("highlight_draw", highlight.draw, command)
                if fast.textbox is None or not canvas.find_all():
                    reject("Missing overlay widgets")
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

    for sample in times.rounds(rounds):
        tabs = sample.measure("affixes_open", open_groups)
        sample.measure("affix_edit", edit)
        tabs.tab_widget.setCurrentIndex(len(groups) - 1)
        page = tabs.tab_widget.currentWidget()
        if not isinstance(page, AffixGroupEditor) or page.item_name != "Armor 23" or widget.affix.name != name:
            reject("Unexpected affix group or edited name")
        sip.delete(tabs)
    sip.delete(widget)


def replay_timers(root: tk.Tk, rounds: int, times: Timings) -> None:
    settings = InfoSettings(check_exp_on_inventory_open=False)
    with (
        patch.object(info_window, "load_settings", return_value=settings) as load,
        patch.object(EventSchedule, "refresh"),
        patch.object(overlay, "is_self_foreground", return_value=True),
        # Only Windows supports the transparent color, and the replay never shows the window.
        patch.object(overlay.OverlayWindow, "attributes"),
        patch.object(info_window.BossTimerOverlay, "state", return_value="normal"),
    ):
        panel = info_window.BossTimerOverlay(root)
        panel.withdraw()
        load.reset_mock()
        for sample in times.rounds(rounds):
            panel.after_cancel(panel._timer_id)
            sample.measure("event_timers", panel._update_timers)
        load.assert_not_called()
        panel.destroy()
