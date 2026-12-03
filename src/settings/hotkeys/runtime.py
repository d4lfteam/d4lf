import threading
from collections import defaultdict, deque
from collections.abc import Callable, Hashable  # ruff: ignore[TC003] - pynput inspects the listener handlers
from functools import cache, partial
from typing import TYPE_CHECKING, cast

from pynput import keyboard

from src.settings.binding.core import _canonicalize_token, _split_hotkey_tokens, normalize_hotkey

if TYPE_CHECKING:
    from pynput.keyboard._win32 import Listener as WindowsListener

_KEYPAD_SCAN_CODES = range(0x47, 0x54)
_EXTENDED_KEY_FLAG = 0x01
_VK_PACKET = 0xE7


@cache
def _controller() -> keyboard.Controller:
    return keyboard.Controller()


def _to_pressable(token: str) -> str | keyboard.Key:
    canonical_token = _canonicalize_token(token)
    if len(canonical_token) == 1:
        return canonical_token
    return getattr(keyboard.Key, canonical_token)


def press(key: str) -> None:
    _controller().press(_to_pressable(key))


def release(key: str) -> None:
    _controller().release(_to_pressable(key))


def send(hotkey: str) -> None:
    keys = [_to_pressable(token) for token in _split_hotkey_tokens(hotkey)]
    for key in keys:
        _controller().press(key)
    for key in reversed(keys):
        _controller().release(key)


class _ListenerEvents:
    def __init__(self) -> None:
        self._scan_codes: deque[int | None] = deque()

    def capture(self, _message: int, data: WindowsListener._KBDLLHOOKSTRUCT) -> bool:
        # pynput calls the Windows hook filter before queueing each listener event.
        # Keep a slot for each event so the callback can recover the raw scan code.
        scan_code = data.scanCode
        is_keypad = (
            data.vkCode != _VK_PACKET and scan_code in _KEYPAD_SCAN_CODES and not data.flags & _EXTENDED_KEY_FLAG
        )
        self._scan_codes.append(scan_code if is_keypad else None)
        return True

    def identity(self, canonical_key: Hashable) -> Hashable:
        scan_code = self._scan_codes.popleft() if self._scan_codes else None
        return canonical_key if scan_code is None else scan_code


class _GlobalHotkeyRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._listener: keyboard.Listener | None = None
        self._events: _ListenerEvents | None = None
        self._next_handle = 1
        self._handle_to_hotkey: dict[int, str] = {}
        self._callbacks: dict[str, dict[int, Callable[[], None]]] = defaultdict(dict)
        self._hotkey_keys: dict[str, frozenset[Hashable]] = {}
        self._pressed_keys: dict[Hashable, Hashable] = {}
        self._active_hotkeys: set[str] = set()

    def _canonicalize_event_key(self, key: Hashable) -> Hashable:
        if self._listener is None:
            return key
        return cast("Hashable", self._listener.canonical(key))

    def _on_press(self, events: _ListenerEvents, key: Hashable) -> None:
        callbacks: list[Callable[[], None]] = []
        with self._lock:
            if events is not self._events:
                return
            canonical_key = self._canonicalize_event_key(key)
            identity = events.identity(canonical_key)
            if identity in self._pressed_keys:
                return

            self._pressed_keys[identity] = canonical_key
            pressed_keys = frozenset(self._pressed_keys.values())
            for hotkey, hotkey_keys in self._hotkey_keys.items():
                if hotkey_keys == pressed_keys and hotkey not in self._active_hotkeys:
                    self._active_hotkeys.add(hotkey)
                    callbacks.extend(self._callbacks[hotkey].values())

        for callback in callbacks:
            callback()

    def _on_release(self, events: _ListenerEvents, key: Hashable) -> None:
        with self._lock:
            if events is not self._events:
                return
            canonical_key = self._canonicalize_event_key(key)
            self._pressed_keys.pop(events.identity(canonical_key), None)
            pressed_keys = frozenset(self._pressed_keys.values())
            self._active_hotkeys = {
                hotkey for hotkey in self._active_hotkeys if self._hotkey_keys[hotkey].issubset(pressed_keys)
            }

    def _restart_listener(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
        self._events = None
        self._pressed_keys.clear()
        self._active_hotkeys.clear()
        if not self._callbacks:
            return
        events = _ListenerEvents()
        self._events = events
        self._listener = keyboard.Listener(
            on_press=partial(self._on_press, events),
            on_release=partial(self._on_release, events),
            win32_event_filter=events.capture,
        )
        self._listener.start()

    def add_hotkey(self, hotkey: str, callback: Callable[[], None]) -> int:
        normalized = normalize_hotkey(hotkey)
        with self._lock:
            handle = self._next_handle
            self._next_handle += 1
            self._handle_to_hotkey[handle] = normalized
            self._callbacks[normalized][handle] = callback
            self._hotkey_keys[normalized] = frozenset(keyboard.HotKey.parse(normalized))
            self._restart_listener()
            return handle

    def remove_hotkey(self, handle: int) -> None:
        with self._lock:
            hotkey = self._handle_to_hotkey.pop(handle)
            callbacks = self._callbacks[hotkey]
            del callbacks[handle]
            if not callbacks:
                del self._callbacks[hotkey]
                del self._hotkey_keys[hotkey]
            self._restart_listener()


_REGISTRY = _GlobalHotkeyRegistry()


def add_hotkey(hotkey: str, callback: Callable[[], None]) -> int:
    return _REGISTRY.add_hotkey(hotkey, callback)


def remove_hotkey(handle: int) -> None:
    _REGISTRY.remove_hotkey(handle)


__all__ = ["add_hotkey", "press", "release", "remove_hotkey", "send"]
