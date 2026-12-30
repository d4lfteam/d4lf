import ctypes
import sys
from typing import TYPE_CHECKING

import pytest

from src.automation import mouse
from src.automation.mouse import Mouse, bezier_points, ease_out_quad, human_curve

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_bezier_points_include_endpoints() -> None:
    assert bezier_points(2, [(0, 0), (10, 10)], 2) == [(0.0, 0.0), (10.0, 10.0)]


def test_ease_out_quad_decelerates_between_zero_and_one() -> None:
    assert ease_out_quad(0.0) == 0.0
    assert ease_out_quad(0.5) == 0.75
    assert ease_out_quad(1.0) == 1.0


def test_human_curve_samples_distorted_points_with_ease_out(mocker: MockerFixture) -> None:
    rng = mocker.patch("src.automation.mouse.np.random.default_rng").return_value
    rng.integers.side_effect = [(3, 6), (3, 6)]
    rng.random.side_effect = [0.0, 0.9] * 3 + [0.0]
    rng.normal.return_value = 2.0

    points = human_curve((0, 0), (9, 9), 2, 5)

    expected = [(0.0, 0.0), (3.375, 5.375), (6.75, 6.75), (7.875, 9.875), (9.0, 9.0)]
    for point, expected_point in zip(points, expected, strict=True):
        assert point == pytest.approx(expected_point)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows virtual desktop")
def test_absolute_mouse_uses_the_virtual_desktop(mocker):
    metrics = {76: -1920, 77: -200, 78: 5760, 79: 2360}
    mocker.patch.object(ctypes.windll.user32, "GetSystemMetrics", side_effect=metrics.__getitem__)
    send = mocker.patch.object(ctypes.windll.user32, "SendInput")
    Mouse.move_direct(-1200, 0)
    event = send.call_args.args[1]._obj.mi
    assert event.dwFlags & 0x4000
    assert event.dx * 5760 // 65536 - 1920 == -1200
    assert event.dy * 2360 // 65536 - 200 == 0


@pytest.mark.parametrize(
    ("positions", "sent"),
    [([(300, 400)], 1), ([(10, 10), (300, 400)], 2), ([(10, 10)] * 3, 3), ([(50, 60)], 1)],
    ids=["arrived", "dropped once", "always dropped", "moved by the user"],
)
def test_move_direct_resends_only_dropped_moves(mocker, positions, sent):
    current = [(10, 10)]
    remaining = iter(positions)

    def move(_x, _y):
        current[0] = next(remaining)

    mocker.patch.object(Mouse, "get_position", side_effect=lambda: current[0])
    injected = mocker.patch.object(mouse, "_move_mouse_abs", side_effect=move)
    Mouse.move_direct(300, 400)
    assert injected.call_args_list == [mocker.call(300, 400)] * sent
