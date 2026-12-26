import atexit
import logging
import sys
from concurrent.futures import Future
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np

    from .core import WindowROI

LOGGER = logging.getLogger(__name__)
IDLE_SECONDS = 2


if sys.platform == "win32" or TYPE_CHECKING:
    from .desktop import Desktop


def _open_desktop() -> Desktop:
    if sys.platform != "win32":
        msg = "Game capture requires Windows"
        raise RuntimeError(msg)
    return Desktop()


class CaptureWorker:
    def __init__(self, on_idle: Callable[[], None] | None = None) -> None:
        self._on_idle = on_idle
        self._requests: SimpleQueue[tuple[WindowROI, Future[np.ndarray] | None] | None] = SimpleQueue()
        self._lock = Lock()
        self._thread: Thread | None = None
        self._closed = False

    def prepare(self, roi: WindowROI) -> None:
        self._submit(roi, None)

    def grab(self, roi: WindowROI) -> np.ndarray:
        result: Future[np.ndarray] = Future()
        self._submit(roi, result)
        return result.result()

    def _submit(self, roi: WindowROI, result: Future[np.ndarray] | None) -> None:
        with self._lock:
            if self._closed:
                msg = "Screen capture worker is closed"
                raise RuntimeError(msg)
            if self._thread is None:
                thread = Thread(target=self._run, name="Screen capture", daemon=True)
                thread.start()
                self._thread = thread
                atexit.register(self.close)
            self._requests.put((roi, result))

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            thread = self._thread
            if thread is not None:
                self._requests.put(None)
        if thread is not None:
            thread.join()
            atexit.unregister(self.close)

    def _run(self) -> None:
        desktop = None
        active = False
        while True:
            try:
                request = self._requests.get(timeout=IDLE_SECONDS if active else None)
            except Empty:
                if self._on_idle is not None:
                    self._on_idle()
                if desktop is not None:
                    desktop.suspend()
                active = False
                continue
            if request is None:
                return
            roi, result = request
            try:
                if desktop is None:
                    desktop = _open_desktop()
                if result is None:
                    desktop.prepare(roi)
                    continue
                active = True
                try:
                    result.set_result(desktop.grab(roi))
                except OSError:
                    # A mode or desktop switch invalidates duplication and can change the adapter.
                    desktop.suspend()
                    desktop = _open_desktop()
                    result.set_result(desktop.grab(roi))
            except Exception as error:
                LOGGER.debug("Screen capture failed", exc_info=True)
                desktop = None
                if result is not None:
                    result.set_exception(error)
            finally:
                del result, request
