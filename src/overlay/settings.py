from dataclasses import dataclass, fields
from datetime import UTC, datetime
from typing import Final

from PyQt6.QtCore import QSettings

_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
WB_REFERENCE_DEFAULT: Final = datetime(2024, 1, 1, tzinfo=UTC)


@dataclass(slots=True)
class InfoSettings:
    x: int = 100
    y: int = 100
    font_size: int = 14
    exp_age_before_refresh: int = 5
    session_total_gold: int = 0
    session_total_exp: int = 0
    font_family: str = "Consolas"
    orientation: str = "horizontal"
    next_boss_name: str = "Unknown"
    show_wb: bool = True
    show_legion: bool = True
    show_ht: bool = True
    show_gold: bool = True
    show_gph: bool = True
    show_total_gold: bool = True
    show_exp: bool = True
    show_eph: bool = True
    show_total_exp: bool = True
    show_t2l: bool = True
    show_next_scan: bool = True
    locked: bool = False
    capture_gold_stats: bool = False
    capture_exp_stats: bool = False
    check_exp_on_inventory_open: bool = True
    exp_bar_pos: tuple[int, ...] | None = None
    wb_reference: datetime = WB_REFERENCE_DEFAULT


def _parse_position(raw: str) -> tuple[int, ...] | None:
    if raw.lower() in {"", "none"}:
        return None
    return tuple(int(part) for part in raw.strip("()").replace(",", " ").split())


def load_settings() -> InfoSettings:
    store = QSettings("d4lf", "InfoOverlay")
    settings = InfoSettings()
    for field in fields(InfoSettings):
        default = getattr(settings, field.name)
        if isinstance(default, bool | str):
            setattr(settings, field.name, store.value(field.name, default, type=type(default)))
        elif isinstance(default, int):
            # QSettings narrows type=int to 32 bits, which wraps the unbounded session totals.
            setattr(settings, field.name, int(store.value(field.name, str(default), type=str)))
    settings.exp_bar_pos = _parse_position(store.value("exp_bar_pos", "None", type=str))
    raw_reference = store.value("wb_reference", WB_REFERENCE_DEFAULT.strftime(_DATETIME_FORMAT), type=str)
    settings.wb_reference = datetime.strptime(raw_reference, _DATETIME_FORMAT).replace(tzinfo=UTC)
    return settings


@dataclass
class _CapturePreferences:
    revision: int = 0
    scan_revision: int = 0


_capture = _CapturePreferences()


def scan_revision() -> int:
    return _capture.scan_revision


def capture_revision() -> int:
    return _capture.revision


def save_settings(settings: InfoSettings, *keys: str) -> None:
    # Persist only ``keys`` so writers never clobber values owned by another writer.
    store = QSettings("d4lf", "InfoOverlay")
    for key in keys:
        value = getattr(settings, key)
        if isinstance(value, datetime):
            value = value.strftime(_DATETIME_FORMAT)
        elif key == "exp_bar_pos":
            value = str(value)
        store.setValue(key, value)
    if "check_exp_on_inventory_open" in keys or "exp_age_before_refresh" in keys:
        _capture.scan_revision += 1
    if "capture_gold_stats" in keys or "capture_exp_stats" in keys:
        _capture.revision += 1
