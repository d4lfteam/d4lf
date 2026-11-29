from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSettings

from src.overlay import settings as _settings
from src.overlay.settings import WB_REFERENCE_DEFAULT, InfoSettings, load_settings, save_settings

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def ini_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "overlay.ini"
    monkeypatch.setattr(_settings, "QSettings", lambda *_args: QSettings(str(path), QSettings.Format.IniFormat))
    return path


def test_load_settings_falls_back_to_defaults_for_unparsable_values(ini_path: Path) -> None:
    store = QSettings(str(ini_path), QSettings.Format.IniFormat)
    store.setValue("exp_age_before_refresh", "x")
    store.setValue("exp_bar_pos", "(1, nope)")
    store.setValue("wb_reference", "now")
    store.sync()

    loaded = load_settings()

    assert loaded == InfoSettings()
    assert loaded.wb_reference is WB_REFERENCE_DEFAULT


def test_save_settings_round_trips_only_requested_keys(ini_path: Path) -> None:
    save_settings(InfoSettings(x=7, show_wb=False, exp_bar_pos=(1, 2, 3, 4)), "x", "show_wb", "exp_bar_pos")

    store = QSettings(str(ini_path), QSettings.Format.IniFormat)
    assert sorted(store.allKeys()) == ["exp_bar_pos", "show_wb", "x"]
    assert store.value("exp_bar_pos") == "(1, 2, 3, 4)"
    assert load_settings() == InfoSettings(x=7, show_wb=False, exp_bar_pos=(1, 2, 3, 4))
