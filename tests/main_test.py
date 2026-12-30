from pathlib import Path
from typing import Never

import pytest

import src.main as main_module
from src.settings import SettingsLoadError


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
