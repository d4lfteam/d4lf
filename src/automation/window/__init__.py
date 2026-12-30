import sys

from .core import WindowSpec

if sys.platform == "win32":
    from .backend_windows import is_self_foreground, is_window_foreground, start_detecting_window
else:
    from .backend_noop import is_self_foreground, is_window_foreground, start_detecting_window

__all__ = ["WindowSpec", "is_self_foreground", "is_window_foreground", "start_detecting_window"]
