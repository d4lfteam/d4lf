import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


def singleton[T](cls: type[T]) -> Callable[[], T]:
    instance: T | None = None
    lock = threading.Lock()

    def get_instance() -> T:
        nonlocal instance
        with lock:
            if instance is None:
                instance = cls()
            return instance

    return get_instance
