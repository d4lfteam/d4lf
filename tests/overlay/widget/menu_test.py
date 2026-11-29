import tkinter as tk
from typing import TYPE_CHECKING, cast

import pytest

from src.overlay.settings import InfoSettings
from src.overlay.widget import menu as _widget_menu
from src.overlay.widget.widget import BossTimerOverlay

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.type_aliases import JsonValue


class _FakeWidget:
    geometry_value: str | None

    def __init__(self, *_args: JsonValue, **_kwargs: JsonValue) -> None:
        self.geometry_value = None

    def overrideredirect(self, *, boolean: bool) -> None:
        pass

    def attributes(self, *_args: JsonValue, **_kwargs: JsonValue) -> None:
        pass

    def configure(self, **_kwargs: JsonValue) -> None:
        pass

    def geometry(self, value: str) -> None:
        self.geometry_value = value

    def pack(self, **_kwargs: JsonValue) -> _FakeWidget:
        return self

    def bind(self, *_args: JsonValue, **_kwargs: JsonValue) -> None:
        pass

    def focus_set(self) -> None:
        pass


class _FakeButton(_FakeWidget):
    command: Callable[[], None]

    def config(self, command: Callable[[], None] | None = None, **_kwargs: JsonValue) -> None:
        if command is not None:
            self.command = command

    def click(self) -> None:
        self.command()

    def pack_forget(self) -> None:
        pass


class _FakePopup(_FakeWidget):
    def __init__(self, name: str, events: list[str]) -> None:
        super().__init__()
        self.name = name
        self.events = events
        self.destroyed = False
        events.append(f"open {name}")

    def winfo_exists(self) -> bool:
        return not self.destroyed

    def destroy(self) -> None:
        self.destroyed = True
        self.events.append(f"destroy {self.name}")


@pytest.fixture
def pointer_event() -> tk.Event:
    event = tk.Event()
    event.x_root, event.y_root = 320, 240
    return event


@pytest.fixture
def context_menu(monkeypatch) -> tuple[BossTimerOverlay, dict[str, _FakeButton], list[str]]:
    buttons: dict[str, _FakeButton] = {}
    events: list[str] = []

    def toplevel_factory(_parent: tk.Misc) -> _FakePopup:
        return _FakePopup("settings", events)

    def button_factory(_parent: tk.Misc, *, text: str, **_kwargs: JsonValue) -> _FakeButton:
        button = _FakeButton()
        buttons[text] = button
        return button

    def open_submenu(
        overlay: BossTimerOverlay, _button: tk.Button, submenu_id: str, build_content: Callable[[tk.Toplevel], None]
    ) -> None:
        popup = cast("tk.Toplevel", _FakePopup(submenu_id, events))
        overlay._open_submenus[submenu_id] = popup
        build_content(popup)

    monkeypatch.setattr(_widget_menu.tk, "Toplevel", toplevel_factory)
    monkeypatch.setattr(_widget_menu.tk, "Frame", _FakeWidget)
    monkeypatch.setattr(_widget_menu.tk, "Label", _FakeWidget)
    monkeypatch.setattr(_widget_menu.tk, "Button", button_factory)
    monkeypatch.setattr(BossTimerOverlay, "_open_submenu", open_submenu)

    overlay = object.__new__(BossTimerOverlay)
    overlay.settings = InfoSettings()
    overlay._last_menu_pos = (100, 100)
    overlay._settings_popup = None
    overlay._open_submenus = {}
    return overlay, buttons, events


def test_context_menu_records_pointer_position(context_menu, pointer_event) -> None:
    overlay, _, _ = context_menu

    overlay._show_context_menu(pointer_event)

    assert overlay._last_menu_pos == (320, 240)
    assert cast("_FakePopup", overlay._settings_popup).geometry_value == "+320+240"


def test_context_menu_action_closes_settings_and_submenus(context_menu, monkeypatch, pointer_event) -> None:
    overlay, buttons, events = context_menu
    overlay.settings.capture_exp_stats = True
    monkeypatch.setattr(BossTimerOverlay, "_pick_exp_bar_pos", lambda _self: events.append("pick EXP bar position"))
    overlay._show_context_menu(pointer_event)
    buttons["Exp Config ▶"].click()
    events.clear()

    buttons["Configure EXP Bar Position"].click()

    assert events == ["pick EXP bar position", "destroy settings", "destroy exp_stats_submenu"]
    assert overlay._settings_popup is None
    assert not overlay._open_submenus


def test_context_menu_action_reopens_at_last_position(context_menu, monkeypatch, pointer_event) -> None:
    overlay, buttons, events = context_menu
    overlay.labels_to_resize = []
    monkeypatch.setattr(
        BossTimerOverlay, "_save_settings", lambda self: events.append(f"save size {self.settings.font_size}")
    )
    overlay._show_context_menu(pointer_event)
    original_popup = overlay._settings_popup
    events.clear()

    buttons["Increase Size (+)"].click()

    assert overlay.settings.font_size == 16
    assert events == ["save size 16", "destroy settings", "open settings"]
    assert overlay._settings_popup is not original_popup
    assert cast("_FakePopup", overlay._settings_popup).geometry_value == "+320+240"


def test_font_submenu_lists_every_font_choice(context_menu) -> None:
    overlay, buttons, _ = context_menu
    overlay._show_context_menu(None)
    main_buttons = set(buttons)

    buttons["Font ▶"].click()

    assert [label.lstrip("● ") for label in buttons if label not in main_buttons] == list(_widget_menu.FONT_CHOICES)
