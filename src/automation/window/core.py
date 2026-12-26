import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

if sys.platform == "win32":
    from src.automation.window import backend_windows as platform_backend
else:
    from src.automation.window import backend_noop as platform_backend


@dataclass
class WindowSpec:
    process_name: str
    cached_handle: int | None = field(default=None, init=False, compare=False)
    foreground_probe: Callable[[], bool | None] | None = field(default=None, init=False, compare=False, repr=False)

    def match(self, hwnd: int, check_window_name: bool = True) -> bool:
        window_name_ok = not check_window_name or "diablo" in platform_backend.get_window_name_from_id(hwnd).lower()
        return (
            platform_backend.get_process_from_window_name(hwnd).casefold() == self.process_name.casefold()
            and window_name_ok
        )
