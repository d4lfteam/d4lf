import logging
import queue
import re
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from pywintypes import HANDLEType

from src.perception import backend


@dataclass
class ListenerState:
    connected: bool = False
    last_item: list[str] = field(default_factory=list)


STATE = ListenerState()
_DATA_QUEUE = queue.Queue(maxsize=100)
LOGGER = logging.getLogger(__name__)
MIN_UPPERCASE_LETTER_COUNT = 3


# TTS line prefixes that start an item whose name is not upper case
ITEM_START_PREFIXES = ("Compass", "Escalation Sigil", "Nightmare Sigil", "TRIBUTE OF", "WHISPERING KEY")


def find_item_start(data: list[str]) -> int | None:
    for index in range(len(data) - 1, -1, -1):
        item = data[index]
        if "AFFIXES" in item or "SELECT ALL" in item:
            continue
        if item.startswith(ITEM_START_PREFIXES):
            return index
        if item.isupper() and len(re.sub(r"[^A-Za-z]", "", item)) >= MIN_UPPERCASE_LETTER_COUNT:
            return index
    return None


def filter_data(data: str) -> bool:
    return "Champions who earn the favor of" in data


def fix_data(data: str) -> str:
    for token in ["&apos;", "&quot;", "[FAVORITED ITEM]. ", "ￂﾠ", "(Spiritborn Only)", "[MARKED AS JUNK]. "]:
        data = data.replace(token, "")
    return data.strip()


_SUBSCRIBER_LOCK = threading.Lock()


class _Channel[T]:
    def __init__(self) -> None:
        self._subscribers: set[Callable[[T], None]] = set()

    def publish(self, data: T) -> None:
        with _SUBSCRIBER_LOCK:
            for subscriber in self._subscribers:
                subscriber(data)

    def subscribe(self, subscriber: Callable[[T], None]) -> None:
        with _SUBSCRIBER_LOCK:
            self._subscribers.add(subscriber)

    def unsubscribe(self, subscriber: Callable[[T], None]) -> None:
        with _SUBSCRIBER_LOCK:
            self._subscribers.discard(subscriber)


items = _Channel[list[str]]()
info = _Channel[str]()


def find_item() -> None:
    local_cache: list[str] = []
    while True:
        data = fix_data(_DATA_QUEUE.get())
        lower = data.lower()
        if "gold" in lower or "experience" in lower:
            info.publish(data)
        local_cache.append(data)
        if filter_data(data) or ("mouse button" not in lower and "action button" not in lower):
            continue
        start = find_item_start(local_cache)
        if start is not None:
            STATE.last_item = local_cache[start:]
            LOGGER.debug("Raw TTS payload: %s", STATE.last_item)
            items.publish(STATE.last_item)
        local_cache = []


def set_connected(value: bool) -> None:
    STATE.connected = value


def create_pipe() -> HANDLEType:
    return backend.create_pipe(LOGGER)


def read_pipe() -> None:
    backend.read_pipe(create_pipe, _DATA_QUEUE, LOGGER, set_connected)


def start_connection() -> None:
    backend.start_connection(find_item, read_pipe, LOGGER)
