import threading
import time
import tkinter as tk
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from src.overlay import InventoryExpTracker, is_open, open_overlay, request_close, window
from src.overlay.settings import InfoSettings, load_settings, save_settings
from src.overlay.window import PROGRESS_YELLOW, TEXT, WARNING_ORANGE, BossTimerOverlay
from tests.conftest import widgets

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from src.overlay.statistics import _SessionStats

type ShowOverlay = Callable[[], BossTimerOverlay]


def _texts(overlay: BossTimerOverlay) -> list[str]:
    return [label.cget("text") for label in widgets(overlay._frame, tk.Label) if label.winfo_ismapped()]


def test_overlay_can_be_reopened_but_never_opens_twice(show_overlay: ShowOverlay) -> None:
    first = show_overlay()
    assert show_overlay() is first
    request_close()
    assert not is_open()
    request_close()
    assert show_overlay() is not first
    assert is_open()


def test_concurrent_open_requests_only_create_one_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[tk.Misc] = []

    class FakeOverlay:
        current = None

        def __init__(self, parent: tk.Misc) -> None:
            created.append(parent)

    monkeypatch.setattr(window, "BossTimerOverlay", FakeOverlay)
    threads = [threading.Thread(target=open_overlay) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(created) == 1


def test_only_enabled_events_are_shown_at_the_saved_position(settings_path: Path, show_overlay: ShowOverlay) -> None:
    save_settings(InfoSettings(x=30, y=80, show_legion=False, show_ht=False), "x", "y", "show_legion", "show_ht")
    overlay = show_overlay()

    assert _texts(overlay)[0] == "World Boss:"
    assert len(_texts(overlay)) == 2
    assert (overlay.winfo_x(), overlay.winfo_y() >= 140) == (70, True)


def test_stats_replace_pending_values_and_reset(
    settings_path: Path, stats: _SessionStats, show_overlay: ShowOverlay
) -> None:
    flags = ("capture_gold_stats", "capture_exp_stats", "show_wb", "show_legion", "show_ht")
    save_settings(
        InfoSettings(capture_gold_stats=True, capture_exp_stats=True, show_wb=False, show_legion=False, show_ht=False),
        *flags,
    )
    overlay = show_overlay()
    pending = ["GPH:", "Pending", "|Gained:", "0", "EPH:", "Pending", "|Exp:", "0", "T2L:", "-", "|Next Scan:", "Ready"]
    assert sorted(_texts(overlay)) == sorted(pending)

    stats.on_info_stat("1,000 Gold")
    stats.on_info_stat("Experience: 100 / 500")
    stats.start_time = time.time() - 3600
    for _ in range(3):
        stats.on_info_stat("3,500 Gold")
    stats.on_info_stat("Experience: 300 / 500")
    overlay.update()
    values = _texts(overlay)
    assert {"2,500", "200", "1h 0m"} <= set(values)
    assert "Pending" not in values

    overlay.reset_gold()
    overlay.reset_exp()
    overlay.update()
    assert not {"2,500", "200"} & set(_texts(overlay))
    assert "Pending" not in _texts(overlay)


def test_timers_flash_shortly_before_an_event(show_overlay: ShowOverlay, monkeypatch: pytest.MonkeyPatch) -> None:
    overlay = show_overlay()
    monkeypatch.setattr(window, "until_world_boss", lambda _: timedelta(hours=1, seconds=2, milliseconds=7))
    monkeypatch.setattr(window, "until_legion", lambda _: timedelta(minutes=4))
    monkeypatch.setattr(window, "helltide", lambda _: (timedelta(minutes=6), True))
    monkeypatch.setattr(window, "expansion_helltide", lambda _: (timedelta(minutes=4), False))
    colors = []
    for _ in range(2):
        overlay._update_timers()
        rows = (overlay._world_boss, overlay._legion, overlay._helltide, overlay._expansion_helltide)
        timers = [row.values[0] for row in rows]
        colors.append([timer.cget("fg") for timer in timers])

    assert [timer.cget("text") for timer in timers] == ["1:00:02", "0:04:00", "0:06:00", "0:04:00"]
    assert {color[1] for color in colors} == {WARNING_ORANGE, TEXT}
    assert {color[2] for color in colors} == {PROGRESS_YELLOW}
    assert colors[0][0] == colors[1][0] == colors[0][3] == colors[1][3]


def test_hidden_overlay_polls_without_updating_timers(
    show_overlay: ShowOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    overlay = show_overlay()
    overlay.withdraw()
    monkeypatch.setattr(overlay, "_update_visibility", lambda **_: False)
    monkeypatch.setattr(overlay, "_show_timer", lambda *_: pytest.fail("Updated a hidden timer"))
    overlay._update_timers()


@pytest.mark.parametrize(
    ("scan", "age", "last_exp", "seconds_ago", "expected"),
    [
        (False, 5, 1, 0, "Off"),
        (True, -1, 1, 0, "Never"),
        (True, 5, None, 0, "Ready"),
        (True, 5, 1, 400, "Ready"),
        (True, 5, 1, 59.5, "4m 0s"),
        (True, 1, 1, 14.5, "45s"),
    ],
)
def test_next_scan_text(
    show_overlay: ShowOverlay,
    stats: _SessionStats,
    monkeypatch: pytest.MonkeyPatch,
    scan: bool,
    age: int,
    last_exp: int | None,
    seconds_ago: float,
    expected: str,
) -> None:
    monkeypatch.setattr(window.time, "time", lambda: 10_000.0)
    monkeypatch.setattr(InventoryExpTracker(), "last_hover_time", 10_000 - seconds_ago)
    overlay = show_overlay()
    overlay.settings.check_exp_on_inventory_open = scan
    overlay.settings.exp_age_before_refresh = age
    stats.last_exp = last_exp

    assert overlay._next_scan_text() == expected


def test_drag_moves_and_saves_an_unlocked_overlay(show_overlay: ShowOverlay) -> None:
    overlay = show_overlay()
    label = widgets(overlay, tk.Label)[0]

    def drag() -> None:
        x, y = label.winfo_rootx(), label.winfo_rooty()
        label.event_generate("<Button-1>", x=1, y=1, rootx=x, rooty=y)
        label.event_generate("<B1-Motion>", x=9, y=9, rootx=x + 30, rooty=y + 40)
        overlay.update()
        label.event_generate("<ButtonRelease-1>", x=1, y=1)
        overlay.update()

    start = overlay.winfo_x(), overlay.winfo_y()
    drag()
    assert (overlay.winfo_x(), overlay.winfo_y()) == (start[0] + 30, start[1] + 40)
    assert load_settings().x == start[0] + 30 - 40
    overlay.settings.locked = True
    drag()
    assert (overlay.winfo_x(), overlay.winfo_y()) == (start[0] + 30, start[1] + 40)
