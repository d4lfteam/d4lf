from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from src.overlay.widget import menu as _widget_menu
from src.overlay.widget.widget import BossTimerOverlay

if TYPE_CHECKING:
    import tkinter as tk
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


@dataclass
class _PointerEvent:
    x_root: int
    y_root: int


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
    overlay.font_family = "Consolas"
    overlay.font_size = 14
    overlay.orientation = "horizontal"
    overlay.locked = False
    overlay.settings = {"exp_bar_pos": None, "exp_age_before_refresh": 5}
    overlay.show_wb = overlay.show_legion = overlay.show_ht = True
    overlay.capture_gold_stats = overlay.capture_exp_stats = False
    overlay.show_gph = overlay.show_total_gold = True
    overlay.show_eph = overlay.show_total_exp = overlay.show_t2l = overlay.show_next_scan = True
    overlay._last_menu_pos = (100, 100)
    overlay._settings_popup = None
    overlay._open_submenus = {}
    return overlay, buttons, events


def test_context_menu_records_pointer_position(context_menu) -> None:
    overlay, _, _ = context_menu

    overlay._show_context_menu(_PointerEvent(x_root=320, y_root=240))

    assert overlay._last_menu_pos == (320, 240)
    assert cast("_FakePopup", overlay._settings_popup).geometry_value == "+320+240"


def test_context_menu_action_closes_settings_and_submenus(context_menu, monkeypatch) -> None:
    overlay, buttons, events = context_menu
    overlay.capture_exp_stats = True
    monkeypatch.setattr(BossTimerOverlay, "_pick_exp_bar_pos", lambda _self: events.append("pick EXP bar position"))
    overlay._show_context_menu(_PointerEvent(x_root=320, y_root=240))
    buttons["Exp Config ▶"].click()
    events.clear()

    buttons["Configure EXP Bar Position"].click()

    assert events == ["pick EXP bar position", "destroy settings", "destroy exp_stats_submenu"]
    assert overlay._settings_popup is None
    assert not overlay._open_submenus


def test_context_menu_action_reopens_at_last_position(context_menu, monkeypatch) -> None:
    overlay, buttons, events = context_menu
    overlay.labels_to_resize = []
    monkeypatch.setattr(BossTimerOverlay, "_save_settings", lambda self: events.append(f"save size {self.font_size}"))
    overlay._show_context_menu(_PointerEvent(x_root=320, y_root=240))
    original_popup = overlay._settings_popup
    events.clear()

    buttons["Increase Size (+)"].click()

    assert overlay.font_size == 16
    assert events == ["save size 16", "destroy settings", "open settings"]
    assert overlay._settings_popup is not original_popup
    assert cast("_FakePopup", overlay._settings_popup).geometry_value == "+320+240"
