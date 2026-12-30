import tkinter as tk
from typing import TYPE_CHECKING

import pytest

from src.desktop import overlay as overlay_module
from src.desktop.overlay import BLUE, GOLD, GREEN
from src.paragon.overlay import request_close, run_paragon_overlay, window
from src.paragon.overlay.window import ParagonOverlay
from src.settings import get_settings
from tests.conftest import button, click, press_escape, widgets

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.profiles import ParagonPayloadModel

type OpenOverlay = Callable[[], ParagonOverlay]

SETTINGS, BUILDS = "Settings⚙ ▼", "Builds ▼"


def _press(overlay: ParagonOverlay, widget: tk.Misc) -> None:
    widget.event_generate("<ButtonPress-1>", x=1, y=1)
    overlay.update()


def _build_menu(overlay: ParagonOverlay) -> tk.Toplevel | None:
    return next((child for child in overlay.winfo_children() if isinstance(child, tk.Toplevel)), None)


def test_overlay_covers_the_game_and_shows_the_selected_build(open_overlay: OpenOverlay) -> None:
    overlay = open_overlay()
    labels = [label.cget("text") for label in widgets(overlay, tk.Label)]

    assert overlay.geometry().startswith("1000x700+40+")
    assert labels[:2] == ["Long Name - Step 2", "Full View"]
    assert "Rogue - Bone Breaker - Tears Of - 90°" in labels
    assert (overlay.settings.view.x, overlay.settings.view.y, overlay.settings.view.cell_size) == (579, 24, 36)


def test_grid_controls_change_the_current_view_and_survive_a_restart(open_overlay: OpenOverlay) -> None:
    overlay = open_overlay()
    click(overlay, "⤡", SETTINGS, "+", "+", "-", "→", "→", "↓", "←", "↑", "↑")
    overlay.close()

    overlay = open_overlay()
    view = overlay.settings.compact
    assert button(overlay, "⤢")
    assert overlay.settings.view is view
    assert (view.x, view.y, view.cell_size) == (601, 299, 25)
    assert overlay.settings.full.cell_size == 36

    click(overlay, SETTINGS, "↺")
    assert (overlay.settings.compact.x, overlay.settings.compact.cell_size) == (600, 24)
    assert (overlay.settings.full.x, overlay.settings.full.y) == (555 + 36, 36)


def test_locked_grid_disables_move_and_zoom(open_overlay: OpenOverlay, monkeypatch: pytest.MonkeyPatch) -> None:
    overlay = open_overlay()
    click_through: list[bool] = []
    monkeypatch.setattr(overlay, "_set_click_through", lambda *, enabled: click_through.append(enabled))
    monkeypatch.setattr(overlay, "winfo_pointerx", lambda: 990)
    lock = next(candidate for candidate in widgets(overlay, tk.Button) if candidate.cget("image"))

    click(overlay, SETTINGS)
    lock.invoke()
    assert {str(button(overlay, text).cget("state")) for text in "+-↑↓←→"} == {"disabled"}
    assert click_through[-1] is False
    click(overlay, SETTINGS)
    overlay._update_click_through()
    assert click_through[-1] is True

    lock.invoke()
    assert {str(button(overlay, text).cget("state")) for text in "+-↑↓←→"} == {"normal"}
    assert click_through[-1] is False


def test_menus_close_on_toggle_outside_click_and_escape(open_overlay: OpenOverlay) -> None:
    overlay = open_overlay()
    panel = overlay._settings_panel

    click(overlay, SETTINGS)
    _press(overlay, button(overlay, "+"))
    assert panel.winfo_ismapped()
    assert button(overlay, SETTINGS).cget("fg") == GOLD
    _press(overlay, overlay.canvas)
    assert not panel.winfo_ismapped()

    click(overlay, SETTINGS, BUILDS)
    assert not panel.winfo_ismapped()
    _press(overlay, button(overlay, BUILDS))
    assert _build_menu(overlay) is not None
    click(overlay, BUILDS)
    assert _build_menu(overlay) is None

    click(overlay, BUILDS)
    _press(overlay, overlay.canvas)
    assert _build_menu(overlay) is None

    click(overlay, SETTINGS)
    press_escape(overlay)
    assert not panel.winfo_ismapped()
    click(overlay, BUILDS)
    menu = _build_menu(overlay)
    assert menu is not None
    press_escape(menu)
    assert _build_menu(overlay) is None


def test_build_menu_groups_profiles_and_selects_a_build(open_overlay: OpenOverlay) -> None:
    overlay = open_overlay()
    _press(overlay, next(card for card in widgets(overlay, tk.Label) if "Bone Breaker" in card.cget("text")))
    assert overlay.settings.board_idx == 1

    click(overlay, BUILDS)
    menu = _build_menu(overlay)
    assert menu is not None
    assert [label.cget("text") for label in widgets(menu, tk.Label)] == ["alpha", "zeta"]
    assert all(entry.winfo_width() >= entry.winfo_reqwidth() for entry in widgets(menu, tk.Button))
    click(overlay, "Solo")

    assert _build_menu(overlay) is None
    assert (overlay.settings.profile, overlay.settings.build_name, overlay.settings.board_idx) == ("alpha", "Solo", 0)
    assert "Rogue - End - Tears Of - 90°" in [label.cget("text") for label in widgets(overlay, tk.Label)]


def test_reload_keeps_the_selected_build_and_ignores_missing_builds(
    open_overlay: OpenOverlay, profiles: dict[str, ParagonPayloadModel]
) -> None:
    overlay = open_overlay()
    click(overlay, BUILDS, "Solo", SETTINGS)
    del profiles["zeta"]
    click(overlay, "↻")
    assert (overlay.settings.build_name, overlay.settings.build_idx) == ("Solo", 0)
    assert str(button(overlay, BUILDS).cget("state")) == "disabled"

    profiles.clear()
    click(overlay, "↻")
    assert [build.name for build in overlay.builds] == ["Solo"]


def test_accent_follows_gold_frames_and_colorblind_mode(
    open_overlay: OpenOverlay, monkeypatch: pytest.MonkeyPatch
) -> None:
    overlay = open_overlay()

    def accents() -> set[str]:
        framed = (widget for widget in widgets(overlay, tk.Label, tk.Frame) if int(widget.cget("highlightthickness")))
        return {
            *(widget.cget("highlightbackground") for widget in framed),
            overlay.canvas.itemcget(overlay.canvas.find_all()[0], "outline"),
        }

    assert accents() == {GREEN}
    monkeypatch.setattr(get_settings().general, "colorblind_mode", True)
    overlay._on_config_changed({"general.theme"})
    assert accents() == {GREEN}
    overlay._on_config_changed({"general.colorblind_mode"})
    assert accents() == {BLUE}
    click(overlay, SETTINGS, "★")
    assert accents() == {GOLD}


def test_overlay_follows_the_game_window(
    open_overlay: OpenOverlay, game_roi: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    overlay = open_overlay()
    click(overlay, BUILDS)
    game_roi["left"] = 90
    overlay._poll_window_state()
    overlay.update()
    assert overlay.geometry().startswith("1000x700+90+")
    assert _build_menu(overlay) is None

    monkeypatch.setattr(overlay_module, "is_window_foreground", lambda _: False)
    overlay._last_focus_time = 0
    overlay._poll_window_state()
    assert overlay.state() == "withdrawn"
    click(overlay, SETTINGS)


@pytest.mark.usefixtures("open_overlay")
def test_run_blocks_until_the_overlay_is_closed(tk_root: tk.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window, "get_root", lambda: tk_root)
    shown: list[bool] = []

    def create_and_close(create: Callable[[], None]) -> None:
        create()
        shown.append(ParagonOverlay.current is not None)
        request_close()

    monkeypatch.setattr(window, "call_on_ui_thread", create_and_close)
    run_paragon_overlay()

    assert shown == [True]
    assert ParagonOverlay.current is None
    request_close()


def test_run_without_paragon_data_warns(
    profiles: dict[str, ParagonPayloadModel], caplog: pytest.LogCaptureFixture
) -> None:
    profiles.clear()
    run_paragon_overlay()

    assert "No Paragon data found in loaded profiles." in caplog.text
