import threading
from collections import deque
from collections.abc import Callable, Hashable  # ruff: ignore[TC003] - pynput inspects the listener handlers
from functools import cache, partial
from typing import TYPE_CHECKING, cast

from pynput import keyboard

from src.settings.binding import normalize_hotkey, split_hotkey

if TYPE_CHECKING:
    from pynput.keyboard._win32 import Listener as WindowsListener

_KEYPAD_SCAN_CODES = range(0x47, 0x54)
_EXTENDED_KEY_FLAG = 0x01
_VK_PACKET = 0xE7


@cache
def _controller() -> keyboard.Controller:
    return keyboard.Controller()


def _to_pressable(hotkey: str) -> list[str | keyboard.Key]:
    return [token if len(token) == 1 else getattr(keyboard.Key, token) for token in split_hotkey(hotkey)]


def press(key: str) -> None:
    for pressable in _to_pressable(key):
        _controller().press(pressable)


def release(key: str) -> None:
    for pressable in reversed(_to_pressable(key)):
        _controller().release(pressable)


def send(hotkey: str) -> None:
    press(hotkey)
    release(hotkey)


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
        self._hotkeys: dict[int, tuple[frozenset[Hashable], Callable[[], None]]] = {}
        self._pressed_keys: dict[Hashable, Hashable] = {}
        self._active_handles: set[int] = set()

    def _on_press(self, events: _ListenerEvents, key: Hashable) -> None:
        callbacks: list[Callable[[], None]] = []
        with self._lock:
            if events is not self._events or self._listener is None:
                return
            canonical_key = cast("Hashable", self._listener.canonical(key))
            identity = events.identity(canonical_key)
            if identity in self._pressed_keys:
                return

            self._pressed_keys[identity] = canonical_key
            pressed_keys = frozenset(self._pressed_keys.values())
            for handle, (hotkey_keys, callback) in self._hotkeys.items():
                if hotkey_keys == pressed_keys and handle not in self._active_handles:
                    self._active_handles.add(handle)
                    callbacks.append(callback)

        for callback in callbacks:
            callback()

    def _on_release(self, events: _ListenerEvents, key: Hashable) -> None:
        with self._lock:
            if events is not self._events or self._listener is None:
                return
            canonical_key = cast("Hashable", self._listener.canonical(key))
            self._pressed_keys.pop(events.identity(canonical_key), None)
            pressed_keys = frozenset(self._pressed_keys.values())
            self._active_handles = {
                handle for handle in self._active_handles if self._hotkeys[handle][0].issubset(pressed_keys)
            }

    def _restart_listener(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
        self._events = None
        self._pressed_keys.clear()
        self._active_handles.clear()
        if not self._hotkeys:
            return
        self._events = events = _ListenerEvents()
        self._listener = keyboard.Listener(
            on_press=partial(self._on_press, events),
            on_release=partial(self._on_release, events),
            win32_event_filter=events.capture,
        )
        self._listener.start()

    def add_hotkey(self, hotkey: str, callback: Callable[[], None]) -> int:
        keys = frozenset(keyboard.HotKey.parse(normalize_hotkey(hotkey)))
        with self._lock:
            handle = self._next_handle
            self._next_handle += 1
            self._hotkeys[handle] = keys, callback
            self._restart_listener()
            return handle

    def remove_hotkey(self, handle: int) -> None:
        with self._lock:
            del self._hotkeys[handle]
            self._restart_listener()


_REGISTRY = _GlobalHotkeyRegistry()
add_hotkey = _REGISTRY.add_hotkey
remove_hotkey = _REGISTRY.remove_hotkey
