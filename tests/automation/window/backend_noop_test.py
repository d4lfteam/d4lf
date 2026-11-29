from src.automation.window import backend_noop as backend
from src.automation.window.core import WindowSpec


def test_noop_backend_finds_no_window_and_ignores_control_requests() -> None:
    spec = WindowSpec("Diablo IV.exe")

    assert backend.get_window_spec_id(spec) is None
    assert backend.get_process_from_window_name(1) == ""
    assert not backend.is_window_foreground(spec)
    assert not backend.is_self_foreground()
    backend.start_detecting_window(spec)
    backend.move_window_to_foreground(spec)
    backend.stop_detecting_window()
