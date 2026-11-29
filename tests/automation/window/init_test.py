import sys

import pytest

from src.automation import window
from src.automation.window import core as _core


def test_window_interface_exposes_runtime_operations() -> None:
    assert window.WindowSpec("Diablo IV.exe").process_name == "Diablo IV.exe"
    assert window.get_window_spec_id is _core.platform_backend.get_window_spec_id


def test_non_windows_window_backend_is_safe_for_the_public_interface() -> None:
    if sys.platform == "win32":
        pytest.skip("No-op backend behavior is non-Windows only")
    spec = window.WindowSpec("Diablo IV.exe")

    assert window.get_window_spec_id(spec) is None
    assert not window.is_window_foreground(spec)
    assert not window.is_self_foreground()
