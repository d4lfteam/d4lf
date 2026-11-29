"""Game-window detection and foreground-control interface."""

from .core import WindowSpec, platform_backend

detect_window = platform_backend.detect_window
find_and_set_window_position = platform_backend.find_and_set_window_position
get_window_spec_id = platform_backend.get_window_spec_id
is_self_foreground = platform_backend.is_self_foreground
is_window_foreground = platform_backend.is_window_foreground
move_window_to_foreground = platform_backend.move_window_to_foreground
start_detecting_window = platform_backend.start_detecting_window
stop_detecting_window = platform_backend.stop_detecting_window

__all__ = [
    "WindowSpec",
    "detect_window",
    "find_and_set_window_position",
    "get_window_spec_id",
    "is_self_foreground",
    "is_window_foreground",
    "move_window_to_foreground",
    "start_detecting_window",
    "stop_detecting_window",
]
