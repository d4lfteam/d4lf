from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.automation.window.core import WindowSpec


def is_window_foreground(_window_spec: WindowSpec) -> bool:
    return False


def start_detecting_window(_window_spec: WindowSpec) -> None:
    pass


def is_self_foreground() -> bool:
    return False
