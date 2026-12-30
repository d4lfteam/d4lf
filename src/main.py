import ctypes
import logging
import os
import sys
from functools import partial
from typing import TYPE_CHECKING

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

import src.logger
from src import __version__
from src.app import prepare_runtime_directories, run_backend, show_settings_load_error
from src.autoupdater import start_auto_update
from src.desktop import ICON_PATH
from src.settings import IS_FROZEN, SettingsLoadError, get_settings
lazy from src.app.shell import UnifiedMainWindow

if TYPE_CHECKING:
    from collections.abc import Callable

LOGGER = logging.getLogger(__name__)

if sys.platform == "win32":
    ctypes.windll.shcore.SetProcessDpiAwareness(2)


def main() -> None:
    if sys.platform != "win32":
        LOGGER.info("Running in GUI-only mode on non-Windows. Runtime backend (TTS/automation) is disabled.")
        return

    prepare_runtime_directories()
    settings = get_settings()
    adv = settings.advanced_options
    LOGGER.info("============ D4 Loot Filter %s ============", __version__)

    rows = [
        ("hotkey", "action"),
        (adv.run_vision_mode, "Run/Stop Vision Mode"),
        (adv.info_overlay, "Info Panel Overlay"),
        (adv.toggle_paragon_overlay, "Toggle Paragon Overlay"),
    ]
    if not adv.vision_mode_only:
        rows.extend(
            [
                (adv.run_filter, "Run/Stop Auto Filter (no match = junk)"),
                (adv.run_filter_drop, "Run/Stop Auto Filter (no match = drop)"),
                (adv.run_filter_force_refresh, "Force Run/Stop Filter, Resetting Item Status"),
                (adv.force_refresh_only, "Reset Item Statuses Without A Filter After"),
                (adv.move_to_inv, "Move Items From Chest To Inventory"),
                (adv.move_to_chest, "Move Items From Inventory To Chest"),
            ]
        )
    rows.append((adv.exit_key, "Exit"))
    width = max(len(hotkey) for hotkey, _ in rows)
    for hotkey, action in rows:
        LOGGER.info("%s | %s", hotkey.ljust(width), action)

    if adv.vision_mode_only:
        LOGGER.info("Vision mode only is enabled. All functionality that clicks the screen is disabled.")
    LOGGER.debug("Vision mode type: %s", settings.general.vision_mode_type.value)
    run_backend()


def hide_console() -> None:
    ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)


def _configure_logging(*, stdout: bool, buffer_startup: bool = False) -> None:
    src.logger.setup(enable_stdout=False, buffer_startup=buffer_startup)
    # A settings error goes to the log file with its traceback. The console only gets the short message from run().
    advanced_options = get_settings().advanced_options
    if stdout:
        src.logger.add_console()
    src.logger.apply_settings(advanced_options)


def run() -> int:
    cli_actions: dict[str, Callable[[], None]] = {
        "--autoupdate": start_auto_update,
        "--autoupdatepost": partial(start_auto_update, postprocess=True),
        "--consoleonly": main,
    }
    if len(sys.argv) > 1 and (action := cli_actions.get(sys.argv[1])) is not None:
        try:
            _configure_logging(stdout=True)
        except SettingsLoadError as error:
            print(f"Could not load {error.config_path}; see {error.log_path} for details.", file=sys.stderr)
            return 1
        action()
        return 0

    try:
        _configure_logging(stdout=not IS_FROZEN, buffer_startup=True)
    except SettingsLoadError as error:
        app = QApplication(sys.argv)
        show_settings_load_error(error)
        return 1

    if IS_FROZEN:
        hide_console()
    os.environ["QT_LOGGING_RULES"] = "qt.qpa.window=false"
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = UnifiedMainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
