import time
from contextlib import suppress
from typing import TYPE_CHECKING

import cv2
import numpy as np
import win32gui
from win32api import GetCurrentThreadId
from win32process import AttachThreadInput, GetWindowThreadProcessId

from src.automation import CharInventory, Stash, WindowSpec, is_window_foreground, start_detecting_window
from src.automation.mouse import Mouse
from src.loot.colors import FILTER_COLORS_DEFAULT
from src.perception import (
    abs_window_to_monitor,
    capture,
    game_window_ready,
    run_until_condition,
    tooltip_region,
    window_to_monitor,
)
from src.settings import get_settings, get_ui_coordinates
from src.settings.hotkeys import send

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.automation import Inventory

type Point = tuple[int, int]
type Region = tuple[int, int, int, int]
type Marks = dict[Point, str]

FEEDBACK_TIMEOUT = 2
# The highlight's top bar alone covers over 10,000 pixels at 4K. Text strokes cover far fewer.
HIGHLIGHT_PIXELS = 2000
TEXT_PIXELS = 30
PRESSES_TO_CLEAR = {"unmarked": 0, "favorite": 1, "junk": 2}
COLORS = {
    "match": FILTER_COLORS_DEFAULT.matched,
    "no match": FILTER_COLORS_DEFAULT.no_match,
    "codex upgrade": FILTER_COLORS_DEFAULT.codex_upgrade,
    "ignored": FILTER_COLORS_DEFAULT.unhandled,
}


def feedback(image: np.ndarray, minimum: int) -> str | None:
    pixels = image[:, :, :3]
    for name, color in COLORS.items():
        bgr = np.array(list(bytes.fromhex(color[1:]))[::-1], np.uint8)
        if cv2.countNonZero(cv2.inRange(pixels, bgr, bgr)) >= minimum:
            return name
    return None


def text_region() -> Region:
    width, height = get_ui_coordinates().resolution
    return width // 2, height * 2 // 3, width // 4, height // 4


def highlighted(slot: Point) -> str | None:
    return feedback(capture(force_new=True, region=tooltip_region(slot)), HIGHLIGHT_PIXELS)


def text_shown() -> str | None:
    return feedback(capture(force_new=True, region=text_region()), TEXT_PIXELS)


def presses_between(current: str, wanted: str) -> int:
    return (PRESSES_TO_CLEAR[current] - PRESSES_TO_CLEAR[wanted]) % 3


class Game:
    def __init__(self) -> None:
        self.window = WindowSpec(get_settings().advanced_options.process_name)
        start_detecting_window(self.window)
        if not run_until_condition(game_window_ready, bool, timeout=5)[1]:
            msg = "No Diablo IV window detected"
            raise RuntimeError(msg)
        self.focus()
        self.stash = Stash()
        self.inventory = CharInventory()

    def focus(self) -> None:
        # A starting app can take the focus back shortly after its window appears.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if is_window_foreground(self.window):
                time.sleep(0.5)
                if is_window_foreground(self.window):
                    return
            self._take_focus()
            time.sleep(0.2)
        self.require_focus()

    def _take_focus(self) -> None:
        handle = self.window.cached_handle
        if handle is None:
            return
        foreground = win32gui.GetForegroundWindow()
        # Windows only lets the thread that owns the foreground window hand focus over.
        owner = GetWindowThreadProcessId(foreground)[0] if foreground else 0
        with suppress(win32gui.error):
            if owner:
                AttachThreadInput(GetCurrentThreadId(), owner, True)  # noqa: FBT003
            try:
                win32gui.SetForegroundWindow(handle)
            finally:
                if owner:
                    AttachThreadInput(GetCurrentThreadId(), owner, False)  # noqa: FBT003
            return
        # Windows can refuse the request, for example after the focused app exits. Click the title bar instead.
        left, top, right, _ = win32gui.GetWindowRect(handle)
        title = (left + right) // 2, max(top, 0) + 15
        if win32gui.WindowFromPoint(title) == handle:
            Mouse.move_direct(*title)
            Mouse.click("left")

    def require_focus(self) -> None:
        if not is_window_foreground(self.window):
            msg = "Diablo IV lost focus during the benchmark"
            raise RuntimeError(msg)

    def move(self, point: Point) -> float:
        self.require_focus()
        target = window_to_monitor(point)
        start = time.perf_counter()
        Mouse.move_direct(*target)
        return start

    def leave(self) -> float:
        self.require_focus()
        start = time.perf_counter()
        Mouse.move_direct(*abs_window_to_monitor((0, 0)))
        return start

    def park(self) -> None:
        self.leave()
        time.sleep(0.5)

    def open_tab(self, tab: int) -> Marks:
        self.park()
        if not self.stash.switch_to_tab(tab - 1):
            msg = f"Keep the stash open while benchmarking. Tab {tab} could not be selected"
            raise RuntimeError(msg)
        self.park()
        return self.marks(self.stash)

    def press(self, hotkey: str) -> float:
        self.require_focus()
        start = time.time()
        send(hotkey)
        return start

    def marks(self, inventory: Inventory) -> Marks:
        occupied, _ = inventory.classify(capture(force_new=True, region=inventory.grid.bounds()))
        return {slot.center: "favorite" if slot.is_fav else "junk" if slot.is_junk else "unmarked" for slot in occupied}

    def set_marks(self, tab: int, wanted: Marks) -> None:
        for _ in range(3):
            current = self.open_tab(tab)
            if current == wanted:
                return
            if current.keys() != wanted.keys():
                msg = f"The layout of stash tab {tab} changed, so its item marks were left as they are"
                raise RuntimeError(msg)
            for slot, mark in wanted.items():
                presses = presses_between(current[slot], mark)
                if presses:
                    self.move(slot)
                    time.sleep(0.15)
                for _ in range(presses):
                    self.press("space")
                    time.sleep(0.17)
        msg = f"Item marks on stash tab {tab} could not be set"
        raise RuntimeError(msg)


def wait_for(
    read: Callable[[], str | None], *, shown: bool, start: float, timeout: float = FEEDBACK_TIMEOUT
) -> tuple[float, str | None] | None:
    while time.perf_counter() - start < timeout:
        seen = read()
        if (seen is not None) == shown:
            return (time.perf_counter() - start) * 1000, seen
    return None
