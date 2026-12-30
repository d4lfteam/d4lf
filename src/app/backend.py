import logging
import sys
import time

from PyQt6.QtCore import QObject, pyqtSignal

from src.app.startup import check_for_proper_tts_configuration
from src.autoupdater import notify_if_update
from src.settings import IS_FROZEN, get_settings

if sys.platform == "win32":
    from src.app.handler import ScriptHandler
    from src.automation import WindowSpec, start_detecting_window
    from src.desktop import join_ui_thread
    from src.item.filter import Filter
    from src.perception import game_window_ready, prepare_capture, start_connection

LOGGER = logging.getLogger(__name__)


class BackendWorker(QObject):
    finished = pyqtSignal()
    script_handler = None

    def run(self) -> None:
        if sys.platform != "win32":
            LOGGER.info("GUI-only mode is active on non-Windows. Backend runtime is disabled.")
            self.finished.emit()
            return

        start_connection()
        Filter().load_files()
        if IS_FROZEN:
            notify_if_update()
        else:
            LOGGER.debug("Skipping autoupdate check as code is being run from source.")

        start_detecting_window(WindowSpec(get_settings().advanced_options.process_name))
        while not game_window_ready():
            time.sleep(0.2)
        prepare_capture()
        time.sleep(0.5)

        self.script_handler = ScriptHandler()
        check_for_proper_tts_configuration()
        # Keep the worker alive with the shared Tk loop.
        join_ui_thread()
        self.finished.emit()


def run_backend() -> None:
    BackendWorker().run()
