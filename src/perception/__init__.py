from . import listener as _listener
from .capture import CAMERA
from .geometry import (
    BulletSearchTrace,
    DiagnosticLocatorResult,
    LocatedMarker,
    LocatorDiagnostics,
    LocatorResult,
    locate_affix_markers,
    locate_affix_markers_with_diagnostics,
)
from .image import compare_histograms, crop, identical
from .listener import info as tts_info
from .listener import items as tts_items
from .listener import start_connection
from .matching import SearchConfig, SearchResult, TemplateMatch, match_grayscale_regions, search
from .parser import parse_item_text
from .polling import run_until_condition
from .roi import get_center, to_grid
from .screenshot import save_diagnostic
from .text import clean_str, closest_match, correct_name
from .tooltip import (
    DescrDetection,
    confirmation_crop,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    tooltip_region,
)

capture = CAMERA.grab
prepare_capture = CAMERA.prepare
game_window_ready = CAMERA.is_window_ready
game_window_roi = CAMERA.get_window_roi
monitor_to_window = CAMERA.monitor_to_window
window_to_monitor = CAMERA.window_to_monitor
abs_window_to_monitor = CAMERA.abs_window_to_monitor
update_window_position = CAMERA.update_window_pos
reset_window_position = CAMERA.reset_window_position


def latest_item_lines() -> list[str]:
    return list(_listener.STATE.last_item)


def is_connected() -> bool:
    return _listener.STATE.connected


__all__ = [
    "BulletSearchTrace",
    "DescrDetection",
    "DiagnosticLocatorResult",
    "LocatedMarker",
    "LocatorDiagnostics",
    "LocatorResult",
    "SearchConfig",
    "SearchResult",
    "TemplateMatch",
    "abs_window_to_monitor",
    "capture",
    "clean_str",
    "closest_match",
    "compare_histograms",
    "confirmation_crop",
    "correct_name",
    "crop",
    "find_descr_with_diagnostics",
    "game_window_ready",
    "game_window_roi",
    "get_center",
    "get_separator_match_in_crop",
    "identical",
    "is_connected",
    "latest_item_lines",
    "locate_affix_markers",
    "locate_affix_markers_with_diagnostics",
    "match_grayscale_regions",
    "monitor_to_window",
    "parse_item_text",
    "prepare_capture",
    "reset_window_position",
    "run_until_condition",
    "save_diagnostic",
    "search",
    "start_connection",
    "to_grid",
    "tooltip_region",
    "tts_info",
    "tts_items",
    "update_window_position",
    "window_to_monitor",
]
