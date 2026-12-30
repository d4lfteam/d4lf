import tkinter as tk
from typing import TYPE_CHECKING

from src.desktop.overlay import GOLD
from src.paragon.overlay.window import ParagonOverlay
from tests.conftest import button, click, press_escape, widgets

if TYPE_CHECKING:
    from collections.abc import Callable


type OpenOverlay = Callable[[], ParagonOverlay]

SETTINGS, BUILDS = "Settings⚙ ▼", "Builds ▼"


def _press(overlay: ParagonOverlay, widget: tk.Misc) -> None:
    widget.event_generate("<ButtonPress-1>", x=1, y=1)
    overlay.update()


def _build_menu(overlay: ParagonOverlay) -> tk.Toplevel | None:
    return next((child for child in overlay.winfo_children() if isinstance(child, tk.Toplevel)), None)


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
    click(overlay, "Solo")

    assert _build_menu(overlay) is None
    assert (overlay.settings.profile, overlay.settings.build_name, overlay.settings.board_idx) == ("alpha", "Solo", 0)
    assert "Rogue - End - Tears Of - 90°" in [label.cget("text") for label in widgets(overlay, tk.Label)]
