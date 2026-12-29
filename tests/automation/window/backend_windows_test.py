import importlib
import sys
import types

import pytest

from src.automation.window.core import WindowSpec


@pytest.mark.skipif(sys.platform != "win32", reason="Windows WinAPI backend")
def test_windows_backend_lists_windows() -> None:
    from src.automation.window import backend_windows as backend  # ruff:ignore[PLC0415]

    assert isinstance(backend.list_active_window_ids(), list)


@pytest.fixture
def backend(monkeypatch):
    modules = {
        "win32gui": {
            "ClientToScreen": lambda *_: (0, 0),
            "PumpWaitingMessages": lambda: None,
            "EnumWindows": lambda *_: None,
            "GetClientRect": lambda *_: (0, 0, 0, 0),
            "GetForegroundWindow": lambda: 7,
            "GetWindowText": lambda *_: "Diablo IV",
        },
        "win32process": {"GetWindowThreadProcessId": lambda *_: (0, 0)},
        "pywintypes": {"error": OSError},
    }
    for name, members in modules.items():
        module = types.ModuleType(name)
        module.__dict__.update(members)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, "src.automation.window.backend_windows", raising=False)

    windows_backend = importlib.import_module("src.automation.window.backend_windows")
    yield windows_backend
    monkeypatch.delitem(sys.modules, "src.automation.window.backend_windows", raising=False)


def test_skips_window_with_invalid_pid_when_finding_process(backend, mocker) -> None:
    mocker.patch.object(backend, "list_active_window_ids", return_value=[1, 2])
    mocker.patch.object(backend, "GetWindowThreadProcessId", side_effect=[(0, -12865840), (0, 42)])
    process = mocker.patch.object(backend.psutil, "Process")
    diablo_process = mocker.Mock()
    diablo_process.name.return_value = "Diablo IV.exe"
    process.side_effect = [ValueError("pid must be a positive integer"), diablo_process]

    hwnd = backend.get_window_spec_id(WindowSpec("Diablo IV.exe"))

    assert hwnd == 2


@pytest.mark.parametrize(
    ("name", "process", "window", "process_only"),
    [
        ("Diablo IV", "diablo iv.exe", True, True),
        ("Other", "diablo iv.exe", False, True),
        ("Diablo IV", "browser.exe", False, False),
    ],
)
def test_window_requires_diablo_title_and_process(backend, mocker, name, process, window, process_only) -> None:
    mocker.patch.object(backend, "GetWindowText", return_value=name)
    mocker.patch.object(backend.psutil, "Process").return_value.name.return_value = process
    spec = WindowSpec("Diablo IV.exe")
    assert backend.matches_window(spec, 1) is window
    assert backend.matches_process(spec, 1) is process_only


def test_untitled_game_process_is_used_without_caching_its_handle(backend, mocker) -> None:
    mocker.patch.object(backend, "list_active_window_ids", return_value=[3])
    mocker.patch.object(backend, "GetWindowText", return_value="")
    mocker.patch.object(backend.psutil, "Process").return_value.name.return_value = "Diablo IV.exe"
    spec = WindowSpec("Diablo IV.exe")
    assert backend.get_window_spec_id(spec) == 3
    assert spec.cached_handle is None


@pytest.mark.parametrize("closed_during_lookup", [False, True])
def test_resets_window_position_when_diablo_window_closes(backend, mocker, closed_during_lookup) -> None:
    reset = mocker.patch.object(backend, "reset_window_position")
    mocker.patch.object(backend, "get_window_spec_id", return_value=1 if closed_during_lookup else None)
    mocker.patch.object(backend, "GetClientRect", side_effect=OSError("invalid window handle"))

    assert backend.find_and_set_window_position(WindowSpec("Diablo IV.exe")) is None

    reset.assert_called_once_with()


def test_revalidates_handle_and_rediscovers_restarted_game(backend, mocker) -> None:
    spec = WindowSpec("Diablo IV.exe")
    handles = mocker.patch.object(backend, "list_active_window_ids", side_effect=[[7], [9]])
    process = mocker.patch.object(backend, "get_process_from_window_name", return_value="diablo iv.exe")
    assert backend.get_window_spec_id(spec) == 7
    assert backend.get_window_spec_id(spec) == 7
    handles.assert_called_once()
    process.side_effect = ["other.exe", "diablo iv.exe"]
    assert backend.get_window_spec_id(spec) == 9
    assert handles.call_count == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles")
def test_probe_rejects_reused_process_id_and_window(backend, mocker):
    mocker.patch.object(backend, "GetWindowThreadProcessId", return_value=(1, 20))
    mocker.patch.object(backend, "OpenProcess")
    mocker.patch.object(backend.psutil, "Process").return_value.name.return_value = "Diablo IV.exe"
    wait = mocker.patch.object(backend, "WaitForSingleObject", return_value=backend.WAIT_TIMEOUT)
    check = backend._foreground_probe(7, "diablo iv.exe")
    assert check() is True
    wait.return_value = 0
    assert check() is None
    wait.return_value = backend.WAIT_TIMEOUT
    backend.GetWindowThreadProcessId.return_value = (1, 21)
    assert check() is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows location notifications")
def test_moves_refresh_client_bounds_and_release_hook_on_restart(backend, mocker):
    spec = WindowSpec("Diablo IV.exe")
    mocker.patch.object(backend, "GetWindowThreadProcessId", return_value=(1, 42))
    hook = mocker.patch.object(backend, "SetWinEventHook", return_value=77)
    release = mocker.patch.object(backend, "UnhookWinEvent")
    mocker.patch.object(backend, "get_window_spec_id", side_effect=[7, 9])
    mocker.patch.object(backend, "GetClientRect", return_value=(0, 0, 1920, 1080))
    mocker.patch.object(backend, "ClientToScreen", return_value=(-1840, 50))
    update = mocker.patch.object(backend, "update_window_position")
    wait = mocker.patch.object(backend, "MsgWaitForMultipleObjectsEx", side_effect=[0, 0, backend.WAIT_TIMEOUT])

    def pump():
        moved = hook.call_args.args[3]
        if wait.call_count == 1:
            moved(77, 0, 8, 0, 0, 1, 0)
            moved(77, 0, 7, 1, 0, 1, 0)
        elif wait.call_count == 2:
            update.assert_not_called()
            for _ in range(3):
                moved(77, 0, 7, 0, 0, 1, 0)
        else:
            update.assert_called_once_with(-1840, 50, 1920, 1080)

    mocker.patch.object(backend, "PumpWaitingMessages", side_effect=pump)
    backend._watch_window(spec, 7)
    assert hook.call_args.args[4] == 42
    assert wait.call_count == 3
    release.assert_called_once_with(77)
