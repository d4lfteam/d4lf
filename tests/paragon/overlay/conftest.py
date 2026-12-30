import ctypes
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSettings

from src.desktop import overlay
from src.paragon import NODES_LEN
from src.paragon.overlay import data, window
from src.paragon.overlay.data import load_builds
from src.paragon.overlay.window import ParagonOverlay
from src.profiles import ParagonPayloadModel
from src.settings import get_settings

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable, Iterator
    from pathlib import Path


def _payload(name: str, *steps: list[str]) -> ParagonPayloadModel:
    nodes = [index in {0, 22, NODES_LEN - 1} for index in range(NODES_LEN)]
    boards = [
        [{"Name": board, "Glyph": "rogue-tears_of", "Rotation": 90, "Nodes": nodes} for board in step] for step in steps
    ]
    return ParagonPayloadModel.model_validate({"Name": name, "ParagonBoardsList": boards})


@pytest.fixture
def profiles(monkeypatch: pytest.MonkeyPatch) -> dict[str, ParagonPayloadModel]:
    loaded = {
        "zeta": _payload("maxroll_rogue_Long_Name", ["rogue-start"], ["rogue-start", "rogue-bone-breaker"]),
        "alpha": _payload("Solo", ["rogue-start", "rogue-end"]),
    }
    monkeypatch.setattr(data, "Filter", lambda: SimpleNamespace(get_paragon_filters=lambda: loaded))
    return loaded


@pytest.fixture
def settings_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "paragon.ini"
    monkeypatch.setattr(data, "QSettings", lambda *_: QSettings(str(path), QSettings.Format.IniFormat))
    return path


@pytest.fixture
def game_roi(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    roi = {"left": 40, "top": 60, "width": 1000, "height": 700}
    monkeypatch.setattr(window, "game_window_roi", lambda: roi)
    return roi


@pytest.fixture
def open_overlay(
    tk_root: tk.Tk,
    profiles: dict[str, ParagonPayloadModel],
    settings_path: Path,
    game_roi: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[], ParagonOverlay]]:
    monkeypatch.setattr(overlay, "is_self_foreground", lambda: False)
    monkeypatch.setattr(overlay, "is_window_foreground", lambda _: True)
    monkeypatch.setattr(
        ctypes, "windll", SimpleNamespace(user32=SimpleNamespace(GetDpiForWindow=lambda _: 144)), raising=False
    )
    monkeypatch.setattr(
        window,
        "win32gui",
        SimpleNamespace(
            GetAncestor=lambda *_: 0,
            GetWindowLong=lambda *_: 0,
            SetWindowLong=lambda *_: None,
            SetWindowPos=lambda *_: None,
        ),
        raising=False,
    )
    monkeypatch.setattr(window, "post_to_ui_thread", lambda callback: callback())
    monkeypatch.setattr(get_settings().general, "colorblind_mode", False)

    def create() -> ParagonOverlay:
        ParagonOverlay.current = ParagonOverlay(tk_root, load_builds(), on_close=lambda: None)
        ParagonOverlay.current.update()
        return ParagonOverlay.current

    yield create
    if ParagonOverlay.current is not None:
        ParagonOverlay.current.close()
