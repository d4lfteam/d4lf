from contextlib import suppress
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from typing import Final

from PyQt6.QtCore import QSettings

_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
WB_REFERENCE_DEFAULT: Final = datetime(2024, 1, 1, tzinfo=UTC)
# These integers are read through ``str``, matching how they have always been loaded.
_STRING_INT_KEYS: Final = frozenset({"exp_age_before_refresh", "session_total_gold", "session_total_exp"})


@dataclass(slots=True)
class InfoSettings:
    """Boss-timer overlay settings persisted in the ``d4lf/InfoOverlay`` QSettings store."""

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


def _parse_position(raw: str | None) -> tuple[int, ...] | None:
    if raw is None or not raw or raw.lower() == "none":
        return None
    try:
        return tuple(int(part.strip()) for part in raw.strip("()").replace(",", " ").split())
    except ValueError:
        return None


def load_settings() -> InfoSettings:
    store = QSettings("d4lf", "InfoOverlay")
    settings = InfoSettings()
    for field in fields(InfoSettings):
        default = getattr(settings, field.name)
        if field.name in _STRING_INT_KEYS:
            with suppress(TypeError, ValueError):
                setattr(settings, field.name, int(store.value(field.name, str(default), type=str)))
        elif isinstance(default, int | str):
            value = store.value(field.name, default, type=type(default))
            setattr(settings, field.name, value if isinstance(value, type(default)) else default)
    settings.exp_bar_pos = _parse_position(store.value("exp_bar_pos", None, type=str))
    raw_reference = store.value("wb_reference", WB_REFERENCE_DEFAULT.strftime(_DATETIME_FORMAT), type=str)
    with suppress(TypeError, ValueError):
        settings.wb_reference = datetime.strptime(raw_reference, _DATETIME_FORMAT).replace(tzinfo=UTC)
    return settings


def save_settings(settings: InfoSettings, *keys: str) -> None:
    """Persist only ``keys`` so writers never clobber values owned by another writer."""
    store = QSettings("d4lf", "InfoOverlay")
    for key in keys:
        value = getattr(settings, key)
        if isinstance(value, datetime):
            value = value.strftime(_DATETIME_FORMAT)
        elif key == "exp_bar_pos":
            value = str(value) if value is not None else "None"
        store.setValue(key, value)
