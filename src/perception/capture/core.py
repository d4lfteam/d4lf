import logging
import threading
import time
from typing import TYPE_CHECKING, TypedDict

import numpy as np

from src.perception.image import crop
from src.perception.roi import intersect
from src.settings import get_ui_coordinates

from .worker import CaptureWorker

if TYPE_CHECKING:
    from collections.abc import Sequence

LOGGER = logging.getLogger(__name__)
CACHED_FRAME_MAX_AGE_SECONDS = 0.04


class WindowROI(TypedDict):
    top: int
    left: int
    width: int
    height: int


NO_WINDOW = WindowROI(top=0, left=0, width=0, height=0)


class Cam:
    def __init__(self) -> None:
        self.window_roi = NO_WINDOW
        self.cached_img: np.ndarray | None = None
        self._last_grab = 0.0
        self._window_generation = 0
        self._lock = threading.Lock()
        self._capture_worker = CaptureWorker(self._clear_cache)

    def update_window_pos(self, offset_x: int, offset_y: int, width: int, height: int) -> None:
        roi = WindowROI(top=offset_y, left=offset_x, width=width, height=height)
        with self._lock:
            if self.window_roi == roi:
                return
            res_key = f"{width}x{height}"
            LOGGER.debug(f"Found Window Res: {res_key}")
            # Startup polls for the window without the lock, so scale the coordinates before publishing it.
            get_ui_coordinates().set_resolution(res_key)
            self._set_window(roi)

        if width / height < 16 / 10:
            LOGGER.warning("Aspect ratio is too narrow, please use a wider window. At least 16/10")

    def reset_window_position(self) -> None:
        with self._lock:
            if not self.is_window_ready():
                return
            self._set_window(NO_WINDOW)
        LOGGER.info("Diablo IV window was closed; waiting for a new window.")

    def _set_window(self, roi: WindowROI) -> None:
        self.window_roi = roi
        self._window_generation += 1
        self.cached_img = None

    def _clear_cache(self) -> None:
        with self._lock:
            self.cached_img = None

    def prepare(self) -> None:
        with self._lock:
            if self.is_window_ready():
                self._capture_worker.prepare(self.window_roi)

    def is_window_ready(self) -> bool:
        return self.window_roi["width"] > 0

    def get_window_roi(self) -> WindowROI:
        return self.window_roi.copy()

    def _wait_for_window(self) -> None:
        if self.is_window_ready():
            return
        LOGGER.debug("Wait for window detection")
        while not self.is_window_ready():
            time.sleep(0.05)
        LOGGER.debug("Found window, continue grabbing")

    def grab(self, force_new: bool = False, *, region: tuple[int, int, int, int] | None = None) -> np.ndarray:
        while True:
            self._wait_for_window()
            with self._lock:
                if not self.is_window_ready():
                    continue
                window = self.window_roi
                generation = self._window_generation
                full = (0, 0, window["width"], window["height"])
                bounds = intersect(region or full, full)
                if bounds is None:
                    msg = "Capture region is outside the game window"
                    raise ValueError(msg)
                if (
                    not force_new
                    and self.cached_img is not None
                    and time.perf_counter() - self._last_grab < CACHED_FRAME_MAX_AGE_SECONDS
                ):
                    return self.cached_img if region is None else crop(self.cached_img, bounds)

            x, y, width, height = bounds
            img = self._capture_worker.grab(
                WindowROI(left=window["left"] + x, top=window["top"] + y, width=width, height=height)
            )
            with self._lock:
                if self._window_generation != generation:
                    continue
                if region is None:
                    self._last_grab = time.perf_counter()
                    self.cached_img = img
                return img

    def monitor_to_window(self, monitor_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        return np.asarray(monitor_coord) - np.array([self.window_roi["left"], self.window_roi["top"]])

    def window_to_monitor(self, window_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        return np.asarray(window_coord) + np.array([self.window_roi["left"], self.window_roi["top"]])

    def abs_window_to_monitor(self, abs_window_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        center = np.array([self.window_roi["width"] // 2, self.window_roi["height"] // 2])
        return self.window_to_monitor(np.asarray(abs_window_coord) + center)


CAMERA = Cam()
