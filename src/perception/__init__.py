from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy as np

    from src.item import Item

from . import listener as _listener
from .capture.core import Cam
from .geometry import (
    BulletMatchDiagnostics,
    DiagnosticLocatorResult,
    LocatedMarker,
    LocatorDiagnostics,
    LocatorResult,
    TemplateMatchTrace,
    locate_affix_markers,
    locate_affix_markers_with_diagnostics,
)
from .image import compare_histograms, crop
from .matching import SearchArgs, SearchConfig, SearchResult, TemplateMatch, match_grayscale_regions, search
from .parser.item import parse_item_text
from .polling import run_until_condition
from .roi import get_center, to_grid
from .screenshot import save_diagnostic, screenshot
from .text import clean_str, closest_match, correct_name
from .tooltip import (
    DescrDetection,
    confirmation_crop,
    find_descr,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    tooltip_region,
)

Publisher = _listener.Publisher


def read_latest_item() -> Item | None:
    return parse_item_text(list(_listener.STATE.last_item))


def latest_item_lines() -> list[str]:
    return list(_listener.STATE.last_item)


def is_connected() -> bool:
    return _listener.STATE.connected


def start_connection() -> None:
    _listener.start_connection()


def capture(force_new: bool = False, *, region: tuple[int, int, int, int] | None = None) -> np.ndarray:
    return Cam().grab(force_new=force_new, region=region)


def prepare_capture() -> None:
    Cam().prepare()


def game_window_ready() -> bool:
    return Cam().is_offset_set()


def game_window_roi() -> dict[str, int]:
    roi = Cam().window_roi
    return {"top": roi["top"], "left": roi["left"], "width": roi["width"], "height": roi["height"]}


def monitor_to_window(coordinate: Sequence[int | float] | np.ndarray) -> np.ndarray:
    return Cam().monitor_to_window(coordinate)


def window_to_monitor(coordinate: Sequence[int | float] | np.ndarray) -> np.ndarray:
    return Cam().window_to_monitor(coordinate)


def abs_window_to_monitor(coordinate: Sequence[int | float] | np.ndarray) -> np.ndarray:
    return Cam().abs_window_to_monitor(coordinate)


def update_window_position(offset_x: int, offset_y: int, width: int, height: int) -> None:
    Cam().update_window_pos(offset_x, offset_y, width, height)


def reset_window_position() -> None:
    Cam().reset_window_position()


__all__ = [
    "BulletMatchDiagnostics",
    "DescrDetection",
    "DiagnosticLocatorResult",
    "LocatedMarker",
    "LocatorDiagnostics",
    "LocatorResult",
    "Publisher",
    "SearchArgs",
    "SearchConfig",
    "SearchResult",
    "TemplateMatch",
    "TemplateMatchTrace",
    "abs_window_to_monitor",
    "capture",
    "clean_str",
    "closest_match",
    "compare_histograms",
    "confirmation_crop",
    "correct_name",
    "crop",
    "find_descr",
    "find_descr_with_diagnostics",
    "game_window_ready",
    "game_window_roi",
    "get_center",
    "get_separator_match_in_crop",
    "is_connected",
    "latest_item_lines",
    "locate_affix_markers",
    "locate_affix_markers_with_diagnostics",
    "match_grayscale_regions",
    "monitor_to_window",
    "parse_item_text",
    "prepare_capture",
    "read_latest_item",
    "reset_window_position",
    "run_until_condition",
    "save_diagnostic",
    "screenshot",
    "search",
    "start_connection",
    "to_grid",
    "tooltip_region",
    "update_window_position",
    "window_to_monitor",
]
