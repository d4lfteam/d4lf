import threading


class OverlaySlot[T]:
    def __init__(self) -> None:
        self._overlay: T | None = None
        self._lock = threading.RLock()
        self._close_requested = threading.Event()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    @property
    def close_requested(self) -> threading.Event:
        return self._close_requested

    def get(self) -> T | None:
        with self._lock:
            return self._overlay

    def set(self, overlay: T) -> None:
        with self._lock:
            self._overlay = overlay
            self._close_requested.clear()

    def clear(self, overlay: T | None = None) -> None:
        with self._lock:
            if overlay is None or self._overlay is overlay:
                self._overlay = None

    def is_open(self) -> bool:
        return self.get() is not None

    def request_close(self) -> None:
        self._close_requested.set()
