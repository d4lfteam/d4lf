import tkinter as tk
from typing import TYPE_CHECKING

import pytest

from src.desktop.overlay import GREEN, MUTED, TEXT
from src.loot import get_filter_colors
from src.overlay import menu as menu_module
from src.overlay.menu import FONT_CHOICES
from src.overlay.schedule import EventSchedule
from src.overlay.settings import load_settings
from tests.conftest import button, click, press_escape, widgets

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.overlay.window import BossTimerOverlay


@pytest.fixture
def overlay(show_overlay: Callable[[], BossTimerOverlay], monkeypatch: pytest.MonkeyPatch) -> BossTimerOverlay:
    overlay = show_overlay()
    # Windows of parallel test processes can take the focus, which closes the menu.
    monkeypatch.setattr(overlay, "focus_get", lambda: next(iter(_menus(overlay)), None))
    overlay.event_generate("<Button-3>", x=1, y=1, rootx=320, rooty=240)
    overlay.update()
    return overlay


def _menus(overlay: BossTimerOverlay) -> list[tk.Toplevel]:
    return widgets(overlay, tk.Toplevel)[1:]


def _texts(menu: tk.Toplevel) -> list[str]:
    return [entry.cget("text") for entry in menu.winfo_children() if isinstance(entry, tk.Button)]


def test_right_click_opens_the_menu_at_the_pointer_and_escape_closes_it(overlay: BossTimerOverlay) -> None:
    (menu,) = _menus(overlay)
    assert menu.winfo_x() == 320
    click(overlay, "Exp Config ▶")
    press_escape(_menus(overlay)[1])
    assert _menus(overlay) == []


def test_event_toggle_recolors_and_persists(overlay: BossTimerOverlay) -> None:
    toggle = button(overlay, "World Boss")
    assert toggle.cget("fg") == get_filter_colors().matched
    click(overlay, "World Boss")

    assert toggle.cget("fg") == MUTED
    assert not overlay._world_boss.winfo_ismapped()
    assert not load_settings().show_wb


def test_tracking_toggles_enable_their_options(overlay: BossTimerOverlay) -> None:
    click(overlay, "Exp Config ▶")
    options = ("Show EXP Gained", "EXP Capture Time ▶", "Configure EXP Bar Position")
    assert {str(button(overlay, text).cget("state")) for text in options} == {"disabled"}
    click(overlay, "Track Exp", "Show EXP Per Hour", "Auto-Capture Exp When Inventory Opened")

    assert [button(overlay, text).cget("fg") for text in options] == [GREEN, TEXT, TEXT]
    assert {str(button(overlay, text).cget("state")) for text in options} == {"normal"}
    saved = load_settings()
    assert (saved.capture_exp_stats, saved.show_eph, saved.check_exp_on_inventory_open) == (True, False, False)

    click(overlay, "Gold Config ▶", "Track Gold", "Show Gold Per Hour")
    assert load_settings().capture_gold_stats
    assert overlay._gold.winfo_ismapped()


def test_only_one_submenu_per_level_is_open(overlay: BossTimerOverlay) -> None:
    click(overlay, "Exp Config ▶", "Track Exp", "EXP Capture Time ▶")
    assert len(_menus(overlay)) == 3
    click(overlay, "EXP Capture Time ▶")
    assert len(_menus(overlay)) == 2
    click(overlay, "EXP Capture Time ▶", "Font ▶")
    assert _texts(_menus(overlay)[1]) == [f"{'●' if font == 'Consolas' else ' '} {font}" for font in FONT_CHOICES]
    click(overlay, "Font ▶")
    assert len(_menus(overlay)) == 1


def test_radio_choices_are_saved_and_reopen_the_menu(overlay: BossTimerOverlay) -> None:
    click(overlay, "Exp Config ▶", "Track Exp", "EXP Capture Time ▶", "  Never")
    assert load_settings().exp_age_before_refresh == -1
    assert len(_menus(overlay)) == 1
    click(overlay, "Exp Config ▶", "EXP Capture Time ▶")
    assert "● Never" in _texts(_menus(overlay)[2])

    click(overlay, "Font ▶", "  Arial")
    assert overlay.font.cget("family") == load_settings().font_family == "Arial"


def test_appearance_actions_reopen_the_menu_at_the_same_position(
    overlay: BossTimerOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    refreshed: list[bool] = []
    monkeypatch.setattr(EventSchedule, "refresh", lambda _: refreshed.append(True))
    click(overlay, "Orientation: Horizontal", "Increase Size (+)", "Increase Size (+)", "Decrease Size (-)")
    click(overlay, "Lock Position", "Refresh Timers Now")

    saved = load_settings()
    assert (saved.orientation, saved.font_size, saved.locked) == ("vertical", 16, True)
    assert overlay.font.cget("size") == 16
    assert overlay._legion.winfo_y() > overlay._world_boss.winfo_y()
    assert "Orientation: Vertical" in _texts(_menus(overlay)[0])
    assert _menus(overlay)[0].winfo_x() == 320
    assert button(overlay, "Lock Position").cget("fg") == get_filter_colors().matched
    assert refreshed == [True]


def test_exp_bar_position_can_be_picked_and_reset(overlay: BossTimerOverlay, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menu_module, "monitor_to_window", lambda point: (point[0] - 40, point[1] - 60))
    monkeypatch.setattr(tk.Wm, "attributes", lambda *_: None)
    click(overlay, "Exp Config ▶", "Track Exp", "Configure EXP Bar Position")
    (picker,) = _menus(overlay)
    picker.event_generate("<Button-1>", x=10, y=10, rootx=100, rooty=200)
    picker.event_generate("<B1-Motion>", x=50, y=15, rootx=140, rooty=205)
    (canvas,) = widgets(picker, tk.Canvas)
    assert canvas.coords(canvas.find_all()[-1]) == [10, 10, 50, 15]
    picker.event_generate("<ButtonRelease-1>", x=60, y=15, rootx=150, rooty=205)
    assert _menus(overlay) == []
    assert load_settings().exp_bar_pos == (60, 140, 110, 145)

    overlay.open_menu()
    click(overlay, "Exp Config ▶", "Reset EXP Bar Position")
    assert load_settings().exp_bar_pos is None
    overlay.open_menu()
    click(overlay, "Exp Config ▶")
    assert "Reset EXP Bar Position" not in _texts(_menus(overlay)[1])


def test_reset_stats_clears_the_session(overlay: BossTimerOverlay) -> None:
    overlay._stats.total_gold = overlay._stats.total_exp = 9
    click(overlay, "Reset Stats ▶", "Reset Gold", "Reset Exp")

    assert (overlay._stats.total_gold, overlay._stats.total_exp) == (0, 0)


def test_menu_closes_when_focus_leaves_it(overlay: BossTimerOverlay, monkeypatch: pytest.MonkeyPatch) -> None:
    click(overlay, "Font ▶")
    monkeypatch.setattr(overlay, "focus_get", lambda: _menus(overlay)[-1])
    overlay.check_menu_focus()
    assert len(_menus(overlay)) == 2
    monkeypatch.setattr(overlay, "focus_get", lambda: None)
    overlay.check_menu_focus()
    assert _menus(overlay) == []


def test_close_overlay_from_the_menu(overlay: BossTimerOverlay) -> None:
    button(overlay, "Close Overlay").invoke()

    assert type(overlay).current is None
    assert not overlay.winfo_exists()
