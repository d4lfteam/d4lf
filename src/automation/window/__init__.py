from .core import WindowSpec, platform_backend

is_self_foreground = platform_backend.is_self_foreground
is_window_foreground = platform_backend.is_window_foreground
start_detecting_window = platform_backend.start_detecting_window

__all__ = ["WindowSpec", "is_self_foreground", "is_window_foreground", "start_detecting_window"]
