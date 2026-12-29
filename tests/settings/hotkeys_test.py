import inspect
import typing
from types import SimpleNamespace
from typing import ClassVar

import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

from pynput import keyboard

from src.settings import hotkeys


class _FakeListener:
    instances: ClassVar[list[_FakeListener]] = []

    def __init__(self, on_press, on_release, win32_event_filter=None) -> None:
        self._on_press = on_press
        self._on_release = on_release
        self._win32_event_filter = win32_event_filter
        self.started = False
        self.stopped = False
        self.canonicalized_keys = []
        self.__class__.instances.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def canonical(self, key):
        self.canonicalized_keys.append(key)
        if key in {keyboard.Key.ctrl, keyboard.Key.shift, keyboard.Key.alt, keyboard.Key.cmd}:
            return key
        if key in {keyboard.Key.ctrl_l, keyboard.Key.ctrl_r}:
            return keyboard.Key.ctrl
        if key in {keyboard.Key.shift_l, keyboard.Key.shift_r}:
            return keyboard.Key.shift
        if key in {keyboard.Key.alt_l, keyboard.Key.alt_r}:
            return keyboard.Key.alt
        if key in {keyboard.Key.cmd_l, keyboard.Key.cmd_r}:
            return keyboard.Key.cmd
        if isinstance(key, keyboard.Key) and key.value.vk is not None:
            return keyboard.KeyCode.from_vk(key.value.vk)
        return key

    def press(self, key) -> None:
        self._on_press(key)

    def release(self, key) -> None:
        self._on_release(key)

    def windows_event(self, message: int, vk: int, scan_code: int, flags: int = 0) -> None:
        if self._win32_event_filter is not None:
            data = SimpleNamespace(vkCode=vk, scanCode=scan_code, flags=flags)
            assert self._win32_event_filter(message, data)
        key = keyboard.KeyCode.from_vk(vk)
        if message == 0x0100:
            self.press(key)
        else:
            self.release(key)


@pytest.mark.usefixtures("setup")
class TestGlobalHotkeyRegistry:
    @pytest.fixture
    def setup(self, mocker: MockerFixture) -> None:
        _FakeListener.instances = []
        mocker.patch.object(hotkeys.keyboard, "Listener", _FakeListener)
        self.registry = hotkeys._GlobalHotkeyRegistry()
        self.dispatched = []

    @property
    def listener(self):
        return _FakeListener.instances[-1]

    @staticmethod
    def f11_key():
        return keyboard.KeyCode.from_vk(keyboard.Key.f11.value.vk)

    def add_hotkey(self, hotkey):
        return self.registry.add_hotkey(hotkey, lambda: self.dispatched.append(hotkey))

    def test_unmodified_hotkey_dispatches_once(self) -> None:
        self.add_hotkey("f11")

        self.listener.press(self.f11_key())

        assert self.dispatched == ["f11"]

    @pytest.mark.parametrize(("press_vk", "release_vk"), [(0x61, 0x23), (0x23, 0x61)])
    def test_hotkey_dispatches_after_keypad_release_across_num_lock_toggle(
        self, press_vk: int, release_vk: int
    ) -> None:
        self.add_hotkey("f11")
        listener = self.listener
        f11_vk = self.f11_key().vk

        listener.windows_event(0x0100, press_vk, 0x4F)
        listener.windows_event(0x0100, 0x90, 0x45)
        listener.windows_event(0x0101, 0x90, 0x45)
        listener.windows_event(0x0100, f11_vk, 0x57)
        listener.windows_event(0x0101, f11_vk, 0x57)
        assert self.dispatched == []

        listener.windows_event(0x0101, release_vk, 0x4F)
        listener.windows_event(0x0100, f11_vk, 0x57)

        assert self.dispatched == ["f11"]

    def test_dedicated_end_release_keeps_keypad_end_held(self) -> None:
        self.add_hotkey("f11")
        listener = self.listener
        f11_vk = self.f11_key().vk

        listener.windows_event(0x0100, 0x23, 0x4F)
        listener.windows_event(0x0100, 0x23, 0x4F, flags=0x01)
        listener.windows_event(0x0101, 0x23, 0x4F, flags=0x01)
        listener.windows_event(0x0100, f11_vk, 0x57)

        assert self.dispatched == []

    def test_modified_hotkey_does_not_dispatch_unmodified_hotkey(self) -> None:
        self.add_hotkey("f11")
        self.add_hotkey("shift+f11")

        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())

        assert self.dispatched == ["shift+f11"]

    def test_unmodified_hotkey_does_not_dispatch_when_extra_modifier_is_held(self) -> None:
        self.add_hotkey("f11")

        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())

        assert self.dispatched == []

    def test_most_specific_hotkey_dispatches_when_multiple_modified_hotkeys_share_key(self) -> None:
        self.add_hotkey("ctrl+f11")
        self.add_hotkey("shift+f11")
        self.add_hotkey("ctrl+shift+f11")

        self.listener.press(keyboard.Key.ctrl)
        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())

        assert self.dispatched == ["ctrl+shift+f11"]

    def test_key_repeat_does_not_dispatch_active_hotkey_again(self) -> None:
        self.add_hotkey("shift+f11")

        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())
        self.listener.press(self.f11_key())

        assert self.dispatched == ["shift+f11"]

    def test_hotkey_rearms_after_release(self) -> None:
        self.add_hotkey("shift+f11")

        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())
        self.listener.release(self.f11_key())
        self.listener.press(self.f11_key())

        assert self.dispatched == ["shift+f11", "shift+f11"]

    def test_releasing_modifier_rearms_modified_hotkey(self) -> None:
        self.add_hotkey("shift+f11")

        self.listener.press(keyboard.Key.shift)
        self.listener.press(self.f11_key())
        self.listener.release(keyboard.Key.shift)
        self.listener.press(keyboard.Key.shift)

        assert self.dispatched == ["shift+f11", "shift+f11"]

    def test_left_and_right_modifier_events_are_canonicalized(self) -> None:
        self.add_hotkey("shift+f11")

        self.listener.press(keyboard.Key.shift_l)
        self.listener.press(self.f11_key())
        self.listener.release(keyboard.Key.shift_r)
        self.listener.press(keyboard.Key.shift_r)

        assert self.dispatched == ["shift+f11", "shift+f11"]
        assert self.listener.canonicalized_keys == [
            keyboard.Key.shift_l,
            self.f11_key(),
            keyboard.Key.shift_r,
            keyboard.Key.shift_r,
        ]

    def test_multiple_callbacks_for_same_hotkey_dispatch_together(self) -> None:
        self.add_hotkey("f11")
        self.add_hotkey("f11")

        self.listener.press(self.f11_key())

        assert self.dispatched == ["f11", "f11"]

    def test_removing_one_callback_keeps_remaining_callback_registered(self) -> None:
        first_handle = self.add_hotkey("f11")
        self.add_hotkey("f11")

        self.registry.remove_hotkey(first_handle)
        self.listener.press(self.f11_key())

        assert self.dispatched == ["f11"]

    def test_removing_last_callback_stops_listener_and_clears_hotkey(self) -> None:
        handle = self.add_hotkey("f11")
        active_listener = self.listener

        self.registry.remove_hotkey(handle)

        assert active_listener.stopped
        assert self.registry._listener is None

    def test_restart_clears_pressed_and_active_state(self) -> None:
        self.add_hotkey("shift+f11")
        self.listener.press(keyboard.Key.shift)

        self.add_hotkey("ctrl+f11")

        assert self.registry._pressed_keys == {}
        assert self.registry._active_handles == set()


@pytest.fixture
def uncached_controller():
    hotkeys._controller.cache_clear()
    yield
    hotkeys._controller.cache_clear()


def test_send_presses_in_order_and_releases_in_reverse(mocker: MockerFixture, uncached_controller) -> None:
    constructor = mocker.patch.object(hotkeys.keyboard, "Controller")

    hotkeys.send("ctrl+a")

    constructor.assert_called_once_with()
    assert constructor.return_value.method_calls == [
        mocker.call.press(keyboard.Key.ctrl),
        mocker.call.press("a"),
        mocker.call.release("a"),
        mocker.call.release(keyboard.Key.ctrl),
    ]


@pytest.mark.parametrize("handler_name", ["_on_press", "_on_release"])
def test_listener_handler_signature_is_inspectable(handler_name: str, mocker: MockerFixture) -> None:
    mocker.patch.object(hotkeys.keyboard, "Listener", _FakeListener)
    registry = hotkeys._GlobalHotkeyRegistry()
    registry.add_hotkey("f11", mocker.stub())
    handler = getattr(registry._listener, handler_name)

    inspect.getfullargspec(handler)
    assert tuple(inspect.signature(handler).parameters) == ("key",)
