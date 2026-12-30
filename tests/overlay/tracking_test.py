import time

import pytest

from src.overlay import InventoryExpTracker, tracking
from src.overlay.settings import InfoSettings
from src.settings import get_settings


@pytest.fixture
def moves(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    moves: list[tuple[int, int]] = []
    tracker = InventoryExpTracker()
    monkeypatch.setattr(tracker, "last_hover_time", 0.0)
    monkeypatch.setattr(tracker, "hover_active", False)
    monkeypatch.setattr(tracking, "is_open", lambda: True)
    monkeypatch.setattr(tracking, "move_pointer", lambda x, y: moves.append((x, y)))
    monkeypatch.setattr(tracking, "window_to_monitor", lambda point: point)
    monkeypatch.setattr(tracking, "abs_window_to_monitor", lambda point: point)
    monkeypatch.setattr(tracking, "game_window_roi", lambda: {"width": 1000, "height": 700})
    monkeypatch.setattr(tracking.time, "sleep", lambda _: None)
    monkeypatch.setattr(tracking.threading.Thread, "start", lambda self: self.run())
    monkeypatch.setattr(get_settings().advanced_options, "vision_mode_only", False)
    return moves


def _open_inventory(monkeypatch: pytest.MonkeyPatch, settings: InfoSettings) -> None:
    monkeypatch.setattr(tracking, "load_settings", lambda: settings)
    InventoryExpTracker().on_inventory_open()


@pytest.mark.parametrize(
    ("position", "expected"), [(None, [(500, 690), (0, 0)]), ((1, 2, 3, 4), [(1, 2), (3, 4), (0, 0)])]
)
def test_inventory_hovers_the_experience_bar_once_per_interval(
    moves: list[tuple[int, int]],
    monkeypatch: pytest.MonkeyPatch,
    position: tuple[int, ...] | None,
    expected: list[tuple[int, int]],
) -> None:
    settings = InfoSettings(capture_exp_stats=True, exp_bar_pos=position)
    _open_inventory(monkeypatch, settings)
    _open_inventory(monkeypatch, settings)

    assert moves == expected
    assert InventoryExpTracker().last_hover_time == pytest.approx(time.time(), abs=5)


@pytest.mark.parametrize(
    "settings",
    [
        InfoSettings(),
        InfoSettings(capture_exp_stats=True, check_exp_on_inventory_open=False),
        InfoSettings(capture_exp_stats=True, exp_age_before_refresh=-1),
    ],
)
def test_disabled_scans_do_not_move_the_pointer(
    moves: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch, settings: InfoSettings
) -> None:
    _open_inventory(monkeypatch, settings)

    assert moves == []


def test_closed_overlay_does_not_scan(moves: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracking, "is_open", lambda: False)
    _open_inventory(monkeypatch, InfoSettings(capture_exp_stats=True))

    assert moves == []
