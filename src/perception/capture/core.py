import logging
import threading
import time
from typing import TYPE_CHECKING, ClassVar, Self, TypedDict

import numpy as np

from src.perception.image import crop
from src.perception.roi import intersect
from src.settings import get_ui_coordinates

from .worker import CaptureWorker

if TYPE_CHECKING:
    from collections.abc import Sequence

LOGGER = logging.getLogger(__name__)
CACHED_FRAME_MAX_AGE_SECONDS = 0.04

cached_img_lock = threading.Lock()


class WindowROI(TypedDict):
    top: int
    left: int
    width: int
    height: int


class Cam:
    last_grab: float | None = None
    cached_img: np.ndarray | None = None
    window_offset_set: bool = False
    window_roi: WindowROI
    _window_generation: int = 0

    _instance: ClassVar[Self | None] = None
    _capture_worker: CaptureWorker

    def __new__(cls) -> Self:
        if cls._instance is None:
            cam = super().__new__(cls)
            cam.window_roi = {"top": 0, "left": 0, "width": 0, "height": 0}
            cam._capture_worker = CaptureWorker(cam._clear_cache)
            cls._instance = cam
        return cls._instance

    def update_window_pos(self, offset_x: int, offset_y: int, width: int, height: int) -> None:
        with cached_img_lock:
            roi = WindowROI(top=offset_y, left=offset_x, width=width, height=height)
            if self.window_offset_set and self.window_roi == roi:
                return
            self.window_offset_set = False
            res_key = f"{width}x{height}"
            LOGGER.debug(f"Found Window Res: {res_key}")
            get_ui_coordinates().set_resolution(res_key)
            self.window_roi = roi
            self._window_generation += 1
            self.last_grab = None
            self.cached_img = None
            self.window_offset_set = True

        if width / height < 16 / 10:
            LOGGER.warning("Aspect ratio is too narrow, please use a wider window. At least 16/10")

    def reset_window_position(self) -> None:
        with cached_img_lock:
            if not self.window_offset_set:
                return
            self.window_offset_set = False
            self.window_roi = {"top": 0, "left": 0, "width": 0, "height": 0}
            self._window_generation += 1
            self.last_grab = None
            self.cached_img = None
        LOGGER.info("Diablo IV window was closed; waiting for a new window.")

    def _clear_cache(self) -> None:
        with cached_img_lock:
            self.last_grab = None
            self.cached_img = None

    def prepare(self) -> None:
        with cached_img_lock:
            if self.window_offset_set:
                self._capture_worker.prepare(self.window_roi.copy())

    def is_offset_set(self) -> bool:
        return self.window_offset_set

    def grab(self, force_new: bool = False, region: tuple[int, int, int, int] | None = None) -> np.ndarray:
        waiting_for_window = False
        while True:
            with cached_img_lock:
                if region is not None and self.window_offset_set:
                    bounds = intersect(region, (0, 0, self.window_roi["width"], self.window_roi["height"]))
                    if bounds is None:
                        msg = "Capture region is outside the game window"
                        raise ValueError(msg)
                else:
                    bounds = None
                if (
                    self.window_offset_set
                    and not force_new
                    and self.cached_img is not None
                    and self.last_grab is not None
                    and time.perf_counter() - self.last_grab < CACHED_FRAME_MAX_AGE_SECONDS
                ):
                    return self.cached_img if bounds is None else crop(self.cached_img, bounds)
                window_ready = self.window_offset_set
                window_roi = self.window_roi.copy()
                generation = self._window_generation

            if not window_ready:
                if not waiting_for_window:
                    LOGGER.debug("Wait for window detection")
                    waiting_for_window = True
                time.sleep(0.05)
                continue
            if waiting_for_window:
                LOGGER.debug("Found window, continue grabbing")
                waiting_for_window = False

            if bounds is not None:
                x, y, width, height = bounds
                window_roi = WindowROI(
                    left=window_roi["left"] + x, top=window_roi["top"] + y, width=width, height=height
                )
            img = self._capture_worker.grab(window_roi)
            with cached_img_lock:
                if not self.window_offset_set or self._window_generation != generation:
                    continue
                if region is not None:
                    return img
                self.last_grab = time.perf_counter()
                self.cached_img = img
                return self.cached_img

    def monitor_to_window(self, monitor_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        return np.asarray(monitor_coord) - np.array([self.window_roi["left"], self.window_roi["top"]])

    def window_to_monitor(self, window_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        return np.asarray(window_coord) + np.array([self.window_roi["left"], self.window_roi["top"]])

    def abs_window_to_monitor(self, abs_window_coord: Sequence[int | float] | np.ndarray) -> np.ndarray:
        center = np.array([self.window_roi["width"] // 2, self.window_roi["height"] // 2])
        return self.window_to_monitor(np.asarray(abs_window_coord) + center)
