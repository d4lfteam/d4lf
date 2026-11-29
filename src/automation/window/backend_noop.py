from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.automation.window.core import WindowSpec


def get_window_name_from_id(_hwnd: int) -> str:
    return ""


get_process_from_window_name = get_window_name_from_id


def get_window_spec_id(_window_spec: WindowSpec) -> int | None:
    return None


def is_window_foreground(_window_spec: WindowSpec) -> bool:
    return False


def start_detecting_window(_window_spec: WindowSpec) -> None:
    """Window detection and control are unavailable outside Windows."""


detect_window = find_and_set_window_position = move_window_to_foreground = start_detecting_window


def stop_detecting_window() -> None:
    """There is no detection thread to stop outside Windows."""


def is_self_foreground() -> bool:
    return False
