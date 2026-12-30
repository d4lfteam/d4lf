import logging
import os
import subprocess
from pathlib import Path

import psutil
from PyQt6.QtWidgets import QMessageBox, QWidget

from src.logger import LOG_DIR
from src.settings import SettingsLoadError, VisionModeType, get_settings

SETUP_INSTRUCTIONS_URL = "https://github.com/d4lfteam/d4lf/blob/main/README.md#how-to-setup"
LOGGER = logging.getLogger(__name__)


def show_settings_load_error(error: SettingsLoadError, parent: QWidget | None = None) -> None:
    QMessageBox.critical(
        parent,
        "D4LF settings error",
        f"Could not load settings from:\n{error.config_path}\n\nDetails were written to:\n{error.log_path}",
    )


def prepare_runtime_directories() -> None:
    (LOG_DIR / "screenshots").mkdir(parents=True, exist_ok=True)
    (get_settings().user_dir / "profiles").mkdir(parents=True, exist_ok=True)


def check_for_proper_tts_configuration() -> None:
    d4_dir = next(
        (
            Path(proc.exe()).parent
            for proc in psutil.process_iter(["name", "exe"])
            if proc.name().lower() == "diablo iv.exe"
        ),
        None,
    )
    if d4_dir is None:
        LOGGER.warning(
            "No process named Diablo IV.exe was found and unable to automatically determine if TTS DLL is installed."
        )
    elif not (tts_dll := d4_dir / "saapi64.dll").exists():
        LOGGER.warning(
            f"TTS DLL was not found in {d4_dir}. Have you followed the instructions in {SETUP_INSTRUCTIONS_URL}?"
        )
    else:
        LOGGER.debug(f"TTS DLL found at {tts_dll}")
        try:
            # Windows PowerShell can't load its own modules with the PSModulePath inherited from PowerShell 7.
            env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
            env["D4LF_TTS_DLL"] = str(tts_dll)
            powershell_exe = Path(os.environ["WINDIR"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            # The executable is under WINDIR, and the PowerShell command and arguments are fixed.
            status = subprocess.run(  # noqa: S603
                [str(powershell_exe), "-NoProfile", "-Command", "(Get-AuthenticodeSignature $env:D4LF_TTS_DLL).Status"],
                capture_output=True,
                text=True,
                errors="replace",
                check=True,
                env=env,
            ).stdout.strip()
            if status == "Valid":
                LOGGER.debug(f"{tts_dll} is locally signed and valid.")
            else:
                LOGGER.error(
                    f"saapi64.dll must be signed locally (current status: {status}). "
                    f"Run install_dll.cmd as described in {SETUP_INSTRUCTIONS_URL}"
                )
        except (OSError, subprocess.CalledProcessError) as error:
            LOGGER.error(f"Error checking saapi64.dll signature: {error}")

    settings = get_settings()
    if settings.advanced_options.disable_tts_warning:
        LOGGER.debug("Disable TTS warning is enabled, skipping TTS local prefs check")
        return
    local_prefs = get_d4_local_prefs_file()
    if local_prefs is None:
        LOGGER.warning(
            "Unable to find a Diablo 4 local prefs file. Can't automatically check if TTS is configured properly in-game. "
            "If d4lf is working without issue for you, you can disable this warning by enabling 'disable_tts_warning' in the Advanced settings."
        )
        return

    prefs = local_prefs.read_text(encoding="utf-8")
    if 'UseScreenReader "1"' not in prefs:
        LOGGER.error(
            f"Use Screen Reader is not enabled in Accessibility Settings in D4. No items will be read. Read more about initial setup here: {SETUP_INSTRUCTIONS_URL}"
        )
    if 'UseThirdPartyReader "1"' not in prefs:
        LOGGER.error(
            f"3rd Party Screen Reader is not enabled in D4. No items will be read. Read more about initial setup here: {SETUP_INSTRUCTIONS_URL}"
        )
    if 'FontScale "2"' in prefs and settings.general.vision_mode_type == VisionModeType.highlight_matches:
        LOGGER.error(
            "A font scale set to Large is not supported when using the highlight matches vision mode. Change to medium or small in the graphics options, or use the fast vision mode."
        )


def get_d4_local_prefs_file() -> Path | None:
    candidates = [
        Path.home() / documents / "Diablo IV" / "LocalPrefs.txt"
        for documents in ("Documents", "OneDrive/Documents", "OneDrive/MyDocuments")
    ]
    existing = [file for file in candidates if file.exists()]
    return max(existing, key=lambda file: file.stat().st_mtime, default=None)
