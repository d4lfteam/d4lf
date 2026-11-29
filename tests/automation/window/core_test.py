import sys

from src.automation.window import core as _core


def test_window_spec_matches_process_and_window_name(monkeypatch) -> None:
    monkeypatch.setattr(_core.platform_backend, "get_window_name_from_id", lambda _: "Diablo IV")
    monkeypatch.setattr(_core.platform_backend, "get_process_from_window_name", lambda _: "diablo iv.exe")
    assert _core.WindowSpec("Diablo IV.exe").match(1)


def test_window_spec_requires_diablo_window_name_unless_disabled(monkeypatch) -> None:
    monkeypatch.setattr(_core.platform_backend, "get_window_name_from_id", lambda _: "Other")
    monkeypatch.setattr(_core.platform_backend, "get_process_from_window_name", lambda _: "diablo iv.exe")
    assert not _core.WindowSpec("Diablo IV.exe").match(1)
    assert _core.WindowSpec("Diablo IV.exe").match(1, check_window_name=False)


def test_platform_backend_matches_current_platform() -> None:
    expected = "backend_windows" if sys.platform == "win32" else "backend_noop"
    assert _core.platform_backend.__name__.endswith(expected)
