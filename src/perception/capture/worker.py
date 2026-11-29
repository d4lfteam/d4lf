"""Own Windows capture resources on the thread that uses them."""

import atexit
import logging
from concurrent.futures import Future
from contextlib import ExitStack
from queue import SimpleQueue
from threading import Lock, Thread
from typing import TYPE_CHECKING

import numpy as np
from mss import MSS, ScreenShotError

if TYPE_CHECKING:
    from .core import WindowROI

LOGGER = logging.getLogger(__name__)


class CaptureWorker:
    def __init__(self) -> None:
        self._requests: SimpleQueue[tuple[WindowROI, Future[np.ndarray]] | None] = SimpleQueue()
        self._lock = Lock()
        self._thread: Thread | None = None
        self._closed = False

    def grab(self, roi: WindowROI) -> np.ndarray:
        result: Future[np.ndarray] = Future()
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
        return result.result()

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
        with ExitStack() as stack:
            capture: MSS | None = None
            while (request := self._requests.get()) is not None:
                roi, result = request
                try:
                    if capture is None:
                        capture = stack.enter_context(MSS())
                    # MSS gives each screenshot its own BGRA buffer.
                    image = np.asarray(capture.grab(dict(roi)))[:, :, :3]
                except Exception as error:
                    LOGGER.debug("Screen capture failed", exc_info=True)
                    result.set_exception(error)
                    capture = None
                    try:
                        stack.close()
                    except OSError, ScreenShotError:
                        LOGGER.exception("Failed to release screen capture resources")
                else:
                    result.set_result(image)
