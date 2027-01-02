import logging
import queue
import re
import sys
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.settings import MoveItemsType

if sys.platform == "win32":
    from src.perception.pipe import read_pipe

if TYPE_CHECKING:
    from collections.abc import Callable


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
        if item.startswith(ITEM_START_PREFIXES) or (
            item.isupper() and len(re.sub(r"[^A-Za-z]", "", item)) >= MIN_UPPERCASE_LETTER_COUNT
        ):
            return index
    return None


_MARKS = {"[FAVORITED ITEM]. ": MoveItemsType.favorites, "[MARKED AS JUNK]. ": MoveItemsType.junk}


def fix_data(data: str) -> str:
    for token in ["&apos;", "&quot;", *_MARKS, "ￂﾠ", "(Spiritborn Only)"]:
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
marks = _Channel[tuple[str, MoveItemsType]]()


def find_item() -> None:
    local_cache: list[str] = []
    raw: list[str] = []
    while True:
        raw.append(_DATA_QUEUE.get())
        data = fix_data(raw[-1])
        lower = data.lower()
        if "gold" in lower or "experience" in lower:
            info.publish(data)
        local_cache.append(data)
        if "Champions who earn the favor of" in data or ("mouse button" not in lower and "action button" not in lower):
            continue
        start = find_item_start(local_cache)
        if start is not None:
            STATE.last_item = local_cache[start:]
            LOGGER.debug("Raw TTS payload: %s", STATE.last_item)
            items.publish(STATE.last_item)
            # Deliver the item before waking a scan that may subscribe for the next hover.
            for prefix, mark in _MARKS.items():
                if raw[start].startswith(prefix):
                    marks.publish((STATE.last_item[0], mark))
        raw.clear()
        local_cache = []


def set_connected(value: bool) -> None:
    STATE.connected = value


def start_connection() -> None:
    if sys.platform != "win32":
        return
    LOGGER.info("Starting TTS listener. Hover over an item or button to perform the TTS connection.")
    threading.Thread(target=find_item, daemon=True).start()
    threading.Thread(target=read_pipe, args=(_DATA_QUEUE.put, set_connected), daemon=True).start()
