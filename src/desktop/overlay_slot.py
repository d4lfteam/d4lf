import threading


class OverlaySlot[T]:
    def __init__(self) -> None:
        self._overlay: T | None = None
        self._lock = threading.RLock()

    def get(self) -> T | None:
        with self._lock:
            return self._overlay

    def set(self, overlay: T) -> None:
        with self._lock:
            self._overlay = overlay

    def clear(self, overlay: T | None = None) -> None:
        with self._lock:
            if overlay is None or self._overlay is overlay:
                self._overlay = None

    def is_open(self) -> bool:
        return self.get() is not None
