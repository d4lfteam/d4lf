import logging
import queue
import re
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Self

if TYPE_CHECKING:
    from collections.abc import Callable

from src.perception.backend.core import load_backend


@dataclass
class ListenerState:
    connected: bool = False
    last_item: list[str] = field(default_factory=list)


STATE = ListenerState()
_DATA_QUEUE = queue.Queue(maxsize=100)
_backend = load_backend()
LOGGER = logging.getLogger(__name__)
MIN_UPPERCASE_LETTER_COUNT = 3


# TTS line prefixes that start an item whose name is not upper case
ITEM_START_PREFIXES = ("Compass", "Escalation Sigil", "Nightmare Sigil", "TRIBUTE OF", "WHISPERING KEY")


def find_item_start(data: list[str]) -> int | None:
    ignored_words = ["COMPASS AFFIXES", "DUNGEON AFFIXES", "AFFIXES", "SELECT ALL"]
    for index, item in reversed(list(enumerate(data))):
        if any(ignored in item for ignored in ignored_words):
            continue
        if item.startswith(ITEM_START_PREFIXES):
            return index
        if len(re.sub(r"[^A-Za-z]", "", item)) >= MIN_UPPERCASE_LETTER_COUNT and item.isupper():
            return index
    return None


def filter_data(data: str) -> bool:
    return "Champions who earn the favor of" in data


def fix_data(data: str) -> str:
    for token in ["&apos;", "&quot;", "[FAVORITED ITEM]. ", "ￂﾠ", "(Spiritborn Only)", "[MARKED AS JUNK]. "]:
        data = data.replace(token, "")
    return data.strip()


class Publisher:
    _instance: ClassVar[Self | None] = None
    _instance_lock: ClassVar[threading.Lock] = threading.Lock()
    _item_subscribers: set[Callable[..., None]]
    _info_subscribers: set[Callable[..., None]]
    _subscriber_lock: threading.Lock

    def __new__(cls) -> Self:
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._item_subscribers = set()
                cls._instance._info_subscribers = set()
                cls._instance._subscriber_lock = threading.Lock()
        return cls._instance

    def find_item(self) -> None:
        local_cache: list[str] = []
        while True:
            data = fix_data(_DATA_QUEUE.get())
            if "gold" in data.lower() or "experience" in data.lower():
                self.publish_info(data)
            local_cache.append(data)
            if filter_data(data) or not any(word in data.lower() for word in ["mouse button", "action button"]):
                continue
            start = find_item_start(local_cache)
            if start is None:
                continue
            STATE.last_item = local_cache[start:]
            self.publish_item(STATE.last_item)
            local_cache = []

    def publish_item(self, data: list[str]) -> None:
        LOGGER.debug("Raw TTS payload: %s", data)
        with self._subscriber_lock:
            for subscriber in self._item_subscribers:
                subscriber(data)

    def subscribe_item(self, subscriber: Callable[[list[str]], None]) -> None:
        with self._subscriber_lock:
            self._item_subscribers.add(subscriber)

    def unsubscribe_item(self, subscriber: Callable[[list[str]], None]) -> None:
        with self._subscriber_lock:
            self._item_subscribers.discard(subscriber)

    def publish_info(self, data: str) -> None:
        with self._subscriber_lock:
            for subscriber in self._info_subscribers:
                subscriber(data)

    def subscribe_info(self, subscriber: Callable[[str], None]) -> None:
        with self._subscriber_lock:
            self._info_subscribers.add(subscriber)

    def unsubscribe_info(self, subscriber: Callable[[str], None]) -> None:
        with self._subscriber_lock:
            self._info_subscribers.discard(subscriber)


def set_connected(value: bool) -> None:
    STATE.connected = value


def create_pipe() -> int:
    return _backend.create_pipe(LOGGER)


def read_pipe() -> None:
    _backend.read_pipe(create_pipe, _DATA_QUEUE, LOGGER, set_connected)


def start_connection() -> None:
    _backend.start_connection(Publisher().find_item, read_pipe, LOGGER)
