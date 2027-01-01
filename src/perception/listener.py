import logging
import queue
import re
import sys
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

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


def _is_title(item: str) -> bool:
    if "AFFIXES" in item or "SELECT ALL" in item:
        return False
    return item.startswith(ITEM_START_PREFIXES) or (
        item.isupper() and len(re.sub(r"[^A-Za-z]", "", item)) >= MIN_UPPERCASE_LETTER_COUNT
    )


def find_item_start(data: list[str]) -> int | None:
    return next((i for i in reversed(range(len(data))) if _is_title(data[i])), None)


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


def _collect(pending: list[str], line: str) -> None:
    if _is_title(line):
        pending.clear()
        pending.append(line)
    elif pending:
        pending.append(line)


def find_item() -> None:
    pending: list[str] = []
    while True:
        data = fix_data(_DATA_QUEUE.get())
        lower = data.lower()
        if "gold" in lower or "experience" in lower:
            info.publish(data)
        _collect(pending, data)
        if "Champions who earn the favor of" in data or ("mouse button" not in lower and "action button" not in lower):
            continue
        if pending:
            STATE.last_item = pending
            LOGGER.debug("Raw TTS payload: %s", STATE.last_item)
            items.publish(STATE.last_item)
        pending = []


def set_connected(value: bool) -> None:
    STATE.connected = value


def start_connection() -> None:
    if sys.platform != "win32":
        return
    LOGGER.info("Starting TTS listener. Hover over an item or button to perform the TTS connection.")
    threading.Thread(target=find_item, daemon=True).start()
    threading.Thread(target=read_pipe, args=(_DATA_QUEUE.put, set_connected), daemon=True).start()
