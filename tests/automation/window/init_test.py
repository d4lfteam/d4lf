from src.automation import window
from src.automation.window import core as _core


def test_window_interface_exposes_runtime_operations() -> None:
    assert window.WindowSpec("Diablo IV.exe").process_name == "Diablo IV.exe"
    assert window.start_detecting_window is _core.platform_backend.start_detecting_window
