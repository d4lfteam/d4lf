import tkinter as tk
from datetime import UTC, datetime, tzinfo
from typing import Self, override
from unittest.mock import patch

from src.tools.replay.overlays import HiddenBoard, HiddenTimers, WindowSpec, timers

from .common import compare, report, save


class Clock(datetime):
    @classmethod
    @override
    def now(cls, tz: tzinfo | None = None) -> Self:
        return cls(2026, 12, 26, 10, 15, 10, tzinfo=tz)


def panel_test(root: tk.Tk) -> None:
    panel = HiddenTimers(root)
    panel.withdraw()
    panel.settings = timers.load_info_settings()
    panel._is_dragging = False
    panel._settings_popup = None
    panel._win_spec = WindowSpec("Diablo IV")
    panel._flash_toggle = False
    panel.synced_wb = panel.synced_legion = None
    panel.synced_helltide = datetime(2024, 1, 1, tzinfo=UTC)
    labels = panel.wb_timer, panel.legion_timer, panel.ht_timer, panel.next_scan_value_label = [
        tk.Label(panel) for _ in range(4)
    ]

    def tick() -> list[tuple[str, str]]:
        panel._update_timers()
        panel.after_cancel(panel._timer_id)
        return [(w.cget("text"), str(w.cget("fg"))) for w in labels]

    with (
        patch.object(timers, "datetime", Clock),
        patch.object(timers, "is_self_foreground", lambda: False),
        patch.object(timers, "is_window_foreground", lambda _: True),
        patch.object(panel, "deiconify", lambda: None),
    ):

        def reload_tick(_: int) -> list[tuple[str, str]]:
            panel._scan_revision = -1
            return tick()

        compare("timer tick", reload_tick, lambda _: tick())
        load = timers.load_info_settings
        with patch.object(timers, "load_info_settings", wraps=load) as reads:
            panel.settings = timers.load_info_settings()
            before = [reload_tick(i) for i in range(240)]
            count = reads.call_count
            reads.reset_mock()
            panel.settings = timers.load_info_settings()
            after = [tick() for _ in range(240)]
            if before != after:
                raise ValueError
            report("settings loads", [[count, reads.call_count]])


def board_test(root: tk.Tk) -> None:
    writes: dict[HiddenBoard, tuple[int, int]] = {}

    class Board(HiddenBoard):
        def _persist_state(self) -> None:
            writes[self] = (self.grid_x, self.grid_y)

    a, b = Board(root), Board(root)
    for board in (a, b):
        board.redraw()

    def original(_: int) -> tuple[tuple[int, ...], tuple[int, int]]:
        a.grid_x += 1
        a.redraw()
        a._persist_state()
        if a._border_rect is None:
            raise ValueError
        return a._border_rect, writes[a]

    def move(_: int) -> tuple[tuple[int, ...], tuple[int, int]]:
        b._move_grid(1, 0)
        if b._border_rect is None:
            raise ValueError
        return b._border_rect, writes[b]

    compare("nudge", original, move)

    def coords(board: HiddenBoard) -> list[list[float]]:
        return [board.canvas.coords(item) for item in board.canvas.find_all()]

    if coords(a) != coords(b):
        raise ValueError


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    panel_test(root)
    board_test(root)
    root.destroy()
    save("tk")
