import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.app.startup import check_for_proper_tts_configuration, get_d4_local_prefs_file, prepare_runtime_directories


def test_runtime_directories_are_composed_from_settings(monkeypatch, tmp_path) -> None:
    class Settings:
        user_dir = tmp_path / "user"

    monkeypatch.setattr("src.app.startup.get_settings", Settings)
    monkeypatch.setattr("src.app.startup.LOG_DIR", tmp_path / "logs")

    prepare_runtime_directories()

    assert (tmp_path / "logs" / "screenshots").is_dir()
    assert (tmp_path / "user" / "profiles").is_dir()


def test_local_prefs_returns_most_recent_candidate(monkeypatch, tmp_path) -> None:
    documents = tmp_path / "Documents" / "Diablo IV"
    documents.mkdir(parents=True)
    prefs = documents / "LocalPrefs.txt"
    prefs.write_text("prefs", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    assert get_d4_local_prefs_file() == prefs


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows PowerShell")
def test_signature_check_ignores_module_path_inherited_from_powershell_7(monkeypatch, tmp_path, caplog) -> None:
    system_dll = Path(os.environ["WINDIR"]) / "System32" / "kernel32.dll"
    (tmp_path / "saapi64.dll").write_bytes(system_dll.read_bytes())
    # PowerShell 7 puts its own incompatible copy of this module first.
    module = tmp_path / "modules" / "Microsoft.PowerShell.Security"
    module.mkdir(parents=True)
    (module / "Microsoft.PowerShell.Security.psd1").write_text(
        "@{ModuleVersion='7.0.0.0'; PowerShellVersion='7.0'; CmdletsToExport='Get-AuthenticodeSignature'}",
        encoding="utf-8",
    )
    monkeypatch.setenv("PSModulePath", str(module.parent))
    game = SimpleNamespace(name=lambda: "Diablo IV.exe", exe=lambda: str(tmp_path / "Diablo IV.exe"))
    monkeypatch.setattr("src.app.startup.psutil.process_iter", lambda _: [game])
    options = SimpleNamespace(disable_tts_warning=True)
    monkeypatch.setattr("src.app.startup.get_settings", lambda: SimpleNamespace(advanced_options=options))

    with caplog.at_level(logging.DEBUG, logger="src.app.startup"):
        check_for_proper_tts_configuration()

    assert "Error checking saapi64.dll signature" not in caplog.text
    assert "is locally signed and valid" in caplog.text
