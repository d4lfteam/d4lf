from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSettings

from src.overlay import settings as _settings
from src.overlay.settings import InfoSettings, load_settings, save_settings

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def ini_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "overlay.ini"
    monkeypatch.setattr(_settings, "QSettings", lambda *_args: QSettings(str(path), QSettings.Format.IniFormat))
    return path


def test_save_settings_round_trips_only_requested_keys(ini_path: Path) -> None:
    save_settings(InfoSettings(x=7, show_wb=False, exp_bar_pos=(1, 2, 3, 4)), "x", "show_wb", "exp_bar_pos")

    store = QSettings(str(ini_path), QSettings.Format.IniFormat)
    assert sorted(store.allKeys()) == ["exp_bar_pos", "show_wb", "x"]
    assert store.value("exp_bar_pos") == "(1, 2, 3, 4)"
    assert load_settings() == InfoSettings(x=7, show_wb=False, exp_bar_pos=(1, 2, 3, 4))


def test_session_totals_above_32_bit_round_trip(ini_path: Path) -> None:
    big = 2**31 + 12_345
    save_settings(
        InfoSettings(session_total_gold=big, session_total_exp=big * 1000), "session_total_gold", "session_total_exp"
    )

    loaded = load_settings()

    assert loaded.session_total_gold == big
    assert loaded.session_total_exp == big * 1000
