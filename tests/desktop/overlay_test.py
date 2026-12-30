from typing import TYPE_CHECKING

from src.desktop import overlay as overlay_module
from src.desktop.overlay import OverlayWindow, create_popup, is_descendant

if TYPE_CHECKING:
    import tkinter as tk

    import pytest


def test_visibility_follows_the_game_with_a_short_grace_period(tk_root: tk.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    clock, game = [1000.0], [True]
    monkeypatch.setattr(overlay_module.time, "time", lambda: clock[0])
    monkeypatch.setattr(overlay_module, "is_self_foreground", lambda: False)
    monkeypatch.setattr(overlay_module, "is_window_foreground", lambda _: game[0])
    window = OverlayWindow(tk_root, "Overlay")

    assert window._update_visibility(interacting=False)
    game[0] = False
    clock[0] += 0.5
    assert not window._update_visibility(interacting=False)
    assert window.state() == "normal"
    clock[0] += 0.5
    window._update_visibility(interacting=False)
    assert window.state() == "withdrawn"
    assert window._update_visibility(interacting=True)
    assert window.state() == "normal"


def test_is_descendant_walks_master_chain(tk_root: tk.Tk) -> None:
    popup = create_popup(tk_root)
    nested = create_popup(popup)

    assert is_descendant(nested, popup)
    assert is_descendant(popup, popup)
    assert not is_descendant(tk_root, popup)
    assert not is_descendant(None, popup)
