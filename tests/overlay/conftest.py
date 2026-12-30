from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSettings

from src.desktop import overlay
from src.overlay import settings, statistics, window
from src.overlay.schedule import EventSchedule
from src.overlay.window import BossTimerOverlay
from src.settings import get_settings

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable, Iterator
    from pathlib import Path


@pytest.fixture
def settings_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "overlay.ini"
    monkeypatch.setattr(settings, "QSettings", lambda *_: QSettings(str(path), QSettings.Format.IniFormat))
    return path


@pytest.fixture
def stats(settings_path: Path, monkeypatch: pytest.MonkeyPatch) -> statistics._SessionStats:
    stats = statistics._SessionStats()
    monkeypatch.setattr(window, "SessionStats", lambda: stats)
    return stats


@pytest.fixture
def show_overlay(
    tk_root: tk.Tk, stats: statistics._SessionStats, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[], BossTimerOverlay]]:
    monkeypatch.setattr(overlay, "is_self_foreground", lambda: True)
    monkeypatch.setattr(window, "get_root", lambda: tk_root)
    monkeypatch.setattr(window, "call_on_ui_thread", lambda callback: callback())
    monkeypatch.setattr(window, "post_to_ui_thread", lambda callback: callback())
    monkeypatch.setattr(window, "game_window_roi", lambda: {"left": 40, "top": 60, "width": 1000, "height": 700})
    monkeypatch.setattr(EventSchedule, "refresh", lambda _: None)
    monkeypatch.setattr(get_settings().general, "colorblind_mode", False)

    def show() -> BossTimerOverlay:
        window.open_overlay()
        shown = BossTimerOverlay.current
        assert shown is not None
        shown.update()
        return shown

    yield show
    window.request_close()
