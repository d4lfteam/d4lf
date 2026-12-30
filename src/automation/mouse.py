import ctypes
import math
import random
import sys
import time
from typing import TYPE_CHECKING

import numpy as np
from pynput.mouse import Button, Controller

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.type_aliases import Point

_MOUSE = Controller()
_RNG = random.SystemRandom()

_KNOTS_COUNT = 2
_DISTORTION_MEAN = 1
_DISTORTION_STDEV = 1
_DISTORTION_FREQUENCY = 0.4
_MAX_CURSOR_ERROR = 5
_MOVE_ATTEMPTS = 3

# SendInput-based absolute mouse move so Diablo 4's DirectInput/Raw Input pipeline
# detects the cursor travel (SetCursorPos alone is not seen by the game).
if sys.platform == "win32":
    from ctypes import wintypes

    from win32con import SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN, SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN

    _MOUSEEVENTF_MOVE = 0x0001
    _MOUSEEVENTF_ABSOLUTE = 0x8000
    _MOUSEEVENTF_VIRTUALDESK = 0x4000

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("mi", _MOUSEINPUT)]

    def _move_mouse_abs(x: int, y: int) -> None:
        metric = ctypes.windll.user32.GetSystemMetrics
        x -= int(metric(SM_XVIRTUALSCREEN))
        y -= int(metric(SM_YVIRTUALSCREEN))
        inp = _INPUT()
        inp.type = 0  # INPUT_MOUSE
        inp.mi.dx = int((x + 0.5) * 65536 / metric(SM_CXVIRTUALSCREEN))
        inp.mi.dy = int((y + 0.5) * 65536 / metric(SM_CYVIRTUALSCREEN))
        inp.mi.mouseData = 0
        inp.mi.dwFlags = _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK
        inp.mi.time = 0
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

else:

    def _move_mouse_abs(x: int, y: int) -> None:
        _MOUSE.position = (x, y)


def ease_out_quad(n: float) -> float:
    return -n * (n - 2)


def bezier_points(n: int, control_points: list[Point], samples: int) -> list[Point]:
    degree = len(control_points) - 1
    points: list[Point] = []
    for i in range(samples):
        t = int(ease_out_quad(i / (samples - 1)) * (n - 1)) / (n - 1)
        x = y = 0.0
        for k, (px, py) in enumerate(control_points):
            bern = math.comb(degree, k) * t**k * (1 - t) ** (degree - k)
            x += px * bern
            y += py * bern
        points.append((x, y))
    return points


def human_curve(from_point: Point, to_point: Point, offset_boundary: int, target_points: int) -> list[Point]:
    rng = np.random.default_rng()
    left = int(min(from_point[0], to_point[0])) - offset_boundary
    right = int(max(from_point[0], to_point[0])) + offset_boundary
    down = int(min(from_point[1], to_point[1])) - offset_boundary
    up = int(max(from_point[1], to_point[1])) + offset_boundary
    knots_x = rng.integers(left, right, size=_KNOTS_COUNT)
    knots_y = rng.integers(down, up, size=_KNOTS_COUNT)
    knots = [(float(x), float(y)) for x, y in zip(knots_x, knots_y, strict=True)]

    count = int(max(abs(from_point[0] - to_point[0]), abs(from_point[1] - to_point[1]), 2))
    points = bezier_points(count, [from_point, *knots, to_point], target_points)
    points[1:-1] = [
        (x, y + rng.normal(_DISTORTION_MEAN, _DISTORTION_STDEV)) if rng.random() < _DISTORTION_FREQUENCY else (x, y)
        for x, y in points[1:-1]
    ]
    return points


class Mouse:
    @staticmethod
    def move_direct(x: int, y: int) -> None:
        start = Mouse.get_position()
        for _ in range(_MOVE_ATTEMPTS):
            _move_mouse_abs(int(x), int(y))
            # Windows occasionally drops an injected move. A pointer that moved elsewhere belongs to the user.
            if Mouse.at(x, y) or Mouse.get_position() != start:
                return

    @staticmethod
    def at(x: int, y: int) -> bool:
        return math.dist(Mouse.get_position(), (x, y)) <= _MAX_CURSOR_ERROR

    @staticmethod
    def move(
        x: int,
        y: int,
        randomize: int = 5,
        delay_factor: tuple[float, float] = (0.2, 0.3),
        guard: Callable[[], None] | None = None,
    ) -> None:
        from_point = Mouse.get_position()
        if randomize > 0:
            x = int(x) + _RNG.randrange(-randomize, +randomize)
            y = int(y) + _RNG.randrange(-randomize, +randomize)

        dist = math.dist((x, y), from_point)
        offset_boundary = max(10, int(0.08 * dist))
        target_points = min(80, max(12, int(0.05 * dist)))
        points = human_curve(from_point, (x, y), offset_boundary, target_points)

        duration = min(0.3, max(0.05, dist * 0.0004) * _RNG.uniform(delay_factor[0], delay_factor[1]))
        delta = duration / len(points)

        for point in points:
            if guard is not None:
                guard()
            _move_mouse_abs(int(point[0]), int(point[1]))
            time.sleep(delta)
        time.sleep(0.05)

    @staticmethod
    def click(button: str) -> None:
        _MOUSE.click(Button[button])

    @staticmethod
    def get_position() -> tuple[int, int]:
        x, y = _MOUSE.position
        return int(x), int(y)
