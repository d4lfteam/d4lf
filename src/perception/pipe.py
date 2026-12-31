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
ERROR_BROKEN_PIPE = 109
ERROR_MORE_DATA = 234
BUFFER_SIZE = 65536


def create_pipe() -> HANDLEType:
    try:
        return win32pipe.CreateNamedPipe(
            r"\\.\pipe\d4lf-utf16",
            win32pipe.PIPE_ACCESS_DUPLEX,
            win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT,
            1,
            BUFFER_SIZE,
            BUFFER_SIZE,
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


def _read_message(handle: int, buffer: bytearray) -> str:
    status, data = win32file.ReadFile(handle, buffer)
    if status == ERROR_MORE_DATA:
        chunks = [data]
        while status == ERROR_MORE_DATA:
            status, data = win32file.ReadFile(handle, buffer)
            chunks.append(data)
        data = b"".join(chunks)
    return data.decode("utf-16-le", errors="replace")


def read_pipe(publish: Callable[[str], None], set_connected: Callable[[bool], None]) -> Never:
    buffer = bytearray(BUFFER_SIZE)
    while True:
        handle = create_pipe()
        try:
            LOGGER.debug("Waiting for TTS client to connect")
            win32pipe.ConnectNamedPipe(handle, None)
            LOGGER.info("TTS client connected")
            set_connected(True)
            while True:
                if data := _read_message(int(handle), buffer):
                    publish(data)
        except pywintypes.error as error:
            if error.args[0] != ERROR_BROKEN_PIPE:
                LOGGER.exception("TTS pipe failed")
        finally:
            handle.Close()
            LOGGER.info("TTS client disconnected")
            set_connected(False)
