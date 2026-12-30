import logging
import sys
from typing import TYPE_CHECKING, Never

import pywintypes
import win32file
import win32pipe
import win32security
from pywintypes import HANDLEType

if TYPE_CHECKING:
    from collections.abc import Callable

LOGGER = logging.getLogger(__name__)
ERROR_PIPE_BUSY = 231


def create_pipe() -> HANDLEType:
    try:
        return win32pipe.CreateNamedPipe(
            r"\\.\pipe\d4lf",
            win32pipe.PIPE_ACCESS_DUPLEX,
            win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT,
            1,
            65536,
            65536,
            0,
            win32security.SECURITY_ATTRIBUTES(),
        )
    except pywintypes.error as error:
        if error.args[0] == ERROR_PIPE_BUSY:
            LOGGER.error("")
            LOGGER.error("=" * 80)
            LOGGER.error("D4LF IS ALREADY RUNNING")
            LOGGER.error("=" * 80)
            LOGGER.error("")
            LOGGER.error("You already have D4LF running in another window.")
            LOGGER.error("Please close your windows and re-launch.")
            LOGGER.error("")
            LOGGER.error("=" * 80)
            sys.exit(1)
        raise


def read_pipe(publish: Callable[[str], None], set_connected: Callable[[bool], None]) -> Never:
    while True:
        handle = create_pipe()
        LOGGER.debug("Waiting for TTS client to connect")
        win32pipe.ConnectNamedPipe(handle, None)
        LOGGER.info("TTS client connected")
        set_connected(True)
        while True:
            try:
                win32file.ReadFile(int(handle), 0)
                _, _, message_size = win32pipe.PeekNamedPipe(handle, 0)
                _, raw_data = win32file.ReadFile(int(handle), message_size)
            except pywintypes.error:
                LOGGER.exception("Error while reading data")
                break
            data = raw_data.decode().replace("\x00", "")
            if "DISCONNECTED" in data:
                break
            if data:
                publish(data)
        handle.Close()
        LOGGER.info("TTS client disconnected")
        set_connected(False)
