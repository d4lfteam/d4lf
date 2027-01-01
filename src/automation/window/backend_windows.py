import ctypes
import logging
import os
import sys
import threading
import time
from typing import TYPE_CHECKING

import psutil
from pywintypes import error as win32_error
from win32gui import ClientToScreen, EnumWindows, GetClientRect, GetForegroundWindow, GetWindowText
from win32process import GetWindowThreadProcessId

from src.perception import reset_window_position, update_window_position

if sys.platform == "win32":
    from win32api import OpenProcess
    from win32con import EVENT_OBJECT_LOCATIONCHANGE, SYNCHRONIZE, WINEVENT_OUTOFCONTEXT
    from win32event import QS_ALLINPUT, WAIT_TIMEOUT, MsgWaitForMultipleObjectsEx, WaitForSingleObject
    from win32gui import PumpWaitingMessages
    from win32more.Windows.Win32.UI.Accessibility import WINEVENTPROC, SetWinEventHook, UnhookWinEvent

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.automation.window.core import WindowSpec

LOGGER = logging.getLogger(__name__)


def list_active_window_ids() -> list[int]:
    window_list = []
    EnumWindows(lambda win, list_of_win: list_of_win.append(win), window_list)
    return window_list


def get_window_name_from_id(hwnd: int) -> str:
    try:
        return GetWindowText(hwnd)
    except win32_error, OSError:
        return ""


def get_process_from_window_name(hwnd: int) -> str:
    try:
        pid = GetWindowThreadProcessId(hwnd)[1]
        return psutil.Process(pid).name().lower()
    except psutil.Error, win32_error, OSError, ValueError:
        return ""


def matches_window(window_spec: WindowSpec, hwnd: int) -> bool:
    return "diablo" in get_window_name_from_id(hwnd).lower() and matches_process(window_spec, hwnd)


def matches_process(window_spec: WindowSpec, hwnd: int) -> bool:
    return get_process_from_window_name(hwnd).casefold() == window_spec.process_name.casefold()


def get_window_spec_id(window_spec: WindowSpec) -> int | None:
    cached = window_spec.cached_handle
    if cached is not None and matches_window(window_spec, cached):
        return cached
    window_spec.cached_handle = None
    handles = list_active_window_ids()
    for hwnd in handles:
        if matches_window(window_spec, hwnd):
            window_spec.cached_handle = hwnd
            return hwnd
    for hwnd in handles:
        if matches_process(window_spec, hwnd):
            return hwnd
    return None


def start_detecting_window(window_spec: WindowSpec) -> None:
    LOGGER.info(f"Using WinAPI to search for window: {window_spec.process_name}")
    threading.Thread(target=detect_window, args=(window_spec,), daemon=True).start()


def detect_window(window_spec: WindowSpec) -> None:
    while True:
        hwnd = find_and_set_window_position(window_spec)
        if hwnd is None:
            time.sleep(1)
        else:
            _watch_window(window_spec, hwnd)


def find_and_set_window_position(window_spec: WindowSpec) -> int | None:
    hwnd = get_window_spec_id(window_spec)
    if hwnd is not None:
        try:
            _, _, width, height = GetClientRect(hwnd)
            if width > 0 and height > 0:
                update_window_position(*ClientToScreen(hwnd, (0, 0)), width, height)
        except win32_error, OSError:
            pass
        else:
            return hwnd
    reset_window_position()
    return None


def _watch_window(window_spec: WindowSpec, hwnd: int) -> None:
    changed = False

    def moved(hook: int, event: int, window: int, obj: int, child: int, thread: int, timestamp: int) -> None:
        nonlocal changed
        if window == hwnd and obj == 0:
            changed = True

    try:
        _, pid = GetWindowThreadProcessId(hwnd)
    except win32_error, OSError:
        return
    event = EVENT_OBJECT_LOCATIONCHANGE
    callback = WINEVENTPROC(moved)
    hook = SetWinEventHook(event, event, None, callback, pid, 0, WINEVENT_OUTOFCONTEXT)
    if not hook:
        time.sleep(1)
        return
    try:
        while True:
            # Drain a burst of move and DPI notifications before scaling coordinates.
            timeout = MsgWaitForMultipleObjectsEx([], 1000, QS_ALLINPUT, 0) == WAIT_TIMEOUT
            PumpWaitingMessages()
            if changed or timeout:
                changed = False
                if find_and_set_window_position(window_spec) != hwnd:
                    return
    finally:
        UnhookWinEvent(hook)


def _foreground_probe(hwnd: int, name: str) -> Callable[[], bool | None] | None:
    try:
        pid = GetWindowThreadProcessId(hwnd)[1]
        process = OpenProcess(SYNCHRONIZE, 0, pid)
        if psutil.Process(pid).name().casefold() != name.casefold():
            return None
    except psutil.Error, win32_error, OSError, ValueError:
        return None

    def check() -> bool | None:
        try:
            # The process handle stays signalled after exit, even if Windows recycles the PID.
            if (
                GetWindowThreadProcessId(hwnd)[1] != pid
                or "diablo" not in GetWindowText(hwnd).lower()
                or WaitForSingleObject(process, 0) != WAIT_TIMEOUT
            ):
                return None
            return GetForegroundWindow() == hwnd
        except win32_error, OSError:
            return None

    return check


def is_window_foreground(window_spec: WindowSpec) -> bool:
    probe = window_spec.foreground_probe
    if probe is not None and (active := probe()) is not None:
        return active
    window_spec.foreground_probe = None
    hwnd = get_window_spec_id(window_spec)
    if hwnd is None:
        return False
    if hwnd == window_spec.cached_handle:
        window_spec.foreground_probe = _foreground_probe(hwnd, window_spec.process_name)
    return GetForegroundWindow() == hwnd


def is_self_foreground() -> bool:
    lpdw_pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(lpdw_pid))
    return lpdw_pid.value == os.getpid()
