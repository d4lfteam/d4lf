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
    from win32con import SYNCHRONIZE
    from win32event import WAIT_TIMEOUT, WaitForSingleObject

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


def get_window_spec_id(window_spec: WindowSpec) -> int | None:
    cached = window_spec.cached_handle
    if cached is not None and window_spec.match(cached):
        return cached
    window_spec.cached_handle = None
    handles = list_active_window_ids()
    for hwnd in handles:
        if window_spec.match(hwnd):
            window_spec.cached_handle = hwnd
            return hwnd
    for hwnd in handles:
        if window_spec.match(hwnd, check_window_name=False):
            return hwnd
    return None


def start_detecting_window(window_spec: WindowSpec) -> None:
    LOGGER.info(f"Using WinAPI to search for window: {window_spec.process_name}")
    threading.Thread(target=detect_window, args=(window_spec,), daemon=True).start()


def detect_window(window_spec: WindowSpec) -> None:
    while True:
        find_and_set_window_position(window_spec)


def find_and_set_window_position(window_spec: WindowSpec) -> None:
    hwnd = get_window_spec_id(window_spec)
    if hwnd is not None:
        try:
            pos = GetClientRect(hwnd)
            top_left = ClientToScreen(hwnd, (pos[0], pos[1]))
            if pos[2] > 0 and pos[3] > 0:
                update_window_position(top_left[0], top_left[1], pos[2], pos[3])
        except win32_error, OSError:
            reset_window_position()
    else:
        reset_window_position()
    time.sleep(1)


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
