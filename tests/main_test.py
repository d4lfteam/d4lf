import os
import subprocess
import sys
from pathlib import Path
from typing import Never

import pytest

import src.main as main_module
from src.settings import BASE_DIR, SettingsLoadError


@pytest.mark.parametrize(
    ("argument", "expected"),
    [
        ("--autoupdate", ("update", {})),
        ("--autoupdatepost", ("update", {"postprocess": True})),
        ("--consoleonly", ("main", {})),
    ],
)
def test_cli_modes_dispatch_without_starting_qt(monkeypatch, mocker, argument, expected) -> None:
    calls = []
    monkeypatch.setattr(main_module.sys, "argv", ["d4lf", argument])
    monkeypatch.setattr(main_module, "_configure_logging", lambda **kwargs: calls.append(("log", kwargs)))
    monkeypatch.setattr(main_module, "start_auto_update", lambda **kwargs: calls.append(("update", kwargs)))
    monkeypatch.setattr(main_module, "main", lambda: calls.append(("main", {})))
    application = mocker.patch.object(main_module, "QApplication")

    assert main_module.run() == 0
    assert calls == [("log", {"stdout": True}), expected]
    application.assert_not_called()


def test_cli_settings_failure_is_logged_before_load_without_qt(monkeypatch, capsys) -> None:
    calls = []
    error = SettingsLoadError(Path("params.ini"), ValueError("invalid"))
    monkeypatch.setattr(main_module.sys, "argv", ["d4lf", "--autoupdate"])
    monkeypatch.setattr(main_module.src.logger, "setup", lambda **_kwargs: calls.append("setup"))

    def fail_settings_load() -> Never:
        calls.append("load")
        raise error

    monkeypatch.setattr(main_module, "get_settings", fail_settings_load)
    monkeypatch.setattr(main_module, "QApplication", lambda *_args: (_ for _ in ()).throw(AssertionError()))

    assert main_module.run() == 1
    assert calls == ["setup", "load"]
    assert "params.ini" in capsys.readouterr().err


def _run_with_broken_settings(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    (tmp_path / ".d4lf").mkdir()
    (tmp_path / ".d4lf" / "params.ini").write_text("[general\n", encoding="utf-8")
    script = (
        "import pathlib, src.logger, src.main as main;"
        f"src.logger.LOG_DIR = pathlib.Path({str(tmp_path / 'logs')!r});"
        "main.show_settings_load_error = print; raise SystemExit(main.run())"
    )
    home = {"HOME": str(tmp_path), "USERPROFILE": str(tmp_path), "QT_QPA_PLATFORM": "offscreen"}
    return subprocess.run(  # ruff:ignore[S603]
        [sys.executable, "-c", script, *arguments], env=os.environ | home, capture_output=True, text=True, check=False
    )


def test_broken_settings_file_shows_the_error_dialog(tmp_path) -> None:
    result = _run_with_broken_settings(tmp_path)

    assert result.returncode == 1, result.stderr
    assert "Unable to load settings from" in result.stdout


def test_broken_settings_file_prints_a_short_console_error_and_logs_the_traceback(tmp_path) -> None:
    result = _run_with_broken_settings(tmp_path, "--consoleonly")

    assert result.returncode == 1
    assert result.stdout == ""
    [message] = result.stderr.splitlines()
    assert str(tmp_path / ".d4lf" / "params.ini") in message
    assert str(BASE_DIR / "logs") in message
    [log_file] = (tmp_path / "logs").iterdir()
    log = log_file.read_text(encoding="utf-8")
    assert "Traceback" in log
    assert "MissingSectionHeaderError" in log
