import ctypes
import logging
import os
import time
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    import threading

LOGGER = logging.getLogger(__name__)


def kill_thread(thread: threading.Thread) -> None:
    thread_id = thread.ident
    res = ctypes.pythonapi.PyThreadState_SetAsyncExc(thread_id, ctypes.py_object(SystemExit))
    if res > 1:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(thread_id, 0)
        LOGGER.error("Exception raise failure")


def safe_exit(error_code: int = 0) -> None:
    current_pid = os.getpid()
    for proc in psutil.process_iter(["name", "cmdline"]):
        cmdline = proc.info["cmdline"]
        if (
            cmdline
            and proc.pid != current_pid
            and "python" in proc.info["name"].lower()
            and ("main.py" in " ".join(cmdline) or "d4lf" in " ".join(cmdline).lower())
        ):
            try:
                proc.kill()
                proc.wait(timeout=2)
            except psutil.Error as e:
                LOGGER.debug(f"Error killing process {proc.pid}: {e}")

    time.sleep(0.3)
    os._exit(error_code)
