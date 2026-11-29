import logging
import sys
import threading
from io import StringIO
from typing import override

import pytest

from src.logger import (
    apply_settings,
    consume_startup_log_records,
    create_formatter,
    is_configured,
    remove_transient_gui_handlers,
    setup,
)
from src.settings import AdvancedOptionsModel, LogLevels

if sys.platform == "win32":
    from pywintypes import error as win32_error
    from win32console import ENABLE_PROCESSED_OUTPUT, ENABLE_WRAP_AT_EOL_OUTPUT, STD_OUTPUT_HANDLE


class _Terminal(StringIO):
    @override
    def isatty(self) -> bool:
        return True


@pytest.fixture
def isolated_root_logger():
    root_logger = logging.getLogger()
    original_level = root_logger.level
    original_handlers = root_logger.handlers[:]
    root_logger.handlers = []
    try:
        yield root_logger
    finally:
        root_logger.handlers = original_handlers
        root_logger.setLevel(original_level)


def _make_handler(name: str, level: int) -> logging.Handler:
    handler = logging.NullHandler()
    handler.name = name
    handler.setLevel(level)
    return handler


def test_apply_settings_updates_root_and_all_but_file_handler(isolated_root_logger) -> None:
    file_handler = _make_handler("D4LF_FILE", logging.DEBUG)
    console_handler = _make_handler("QT_CONSOLE", logging.DEBUG)
    isolated_root_logger.addHandler(file_handler)
    isolated_root_logger.addHandler(console_handler)
    isolated_root_logger.setLevel(logging.ERROR)

    apply_settings(AdvancedOptionsModel(log_lvl=LogLevels.warning, technical_log_info=True))

    assert isolated_root_logger.level == logging.DEBUG
    assert file_handler.level == logging.DEBUG
    assert file_handler.formatter is None
    assert console_handler.level == logging.WARNING
    assert console_handler.formatter is not None
    formatted = console_handler.formatter.format(_record())
    assert formatted.startswith("\x1b[32m")
    assert formatted.endswith(" | INFO | src.item.filter.engine:1 | item marked junk\x1b[0m")


def test_redirected_console_remains_plain_after_applying_settings(isolated_root_logger, monkeypatch, tmp_path) -> None:
    output = StringIO()
    monkeypatch.setattr(sys, "stdout", output)
    monkeypatch.setattr("src.logger.LOG_DIR", tmp_path)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    setup()
    try:
        apply_settings(AdvancedOptionsModel(log_lvl=LogLevels.warning))
        logging.getLogger("d4lf.test").warning("redirected warning")
        assert output.getvalue().splitlines()[-1] == "redirected warning"
        assert "\x1b[" not in output.getvalue()
    finally:
        for handler in isolated_root_logger.handlers:
            handler.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console API")
@pytest.mark.parametrize("mode_fails", [False, True])
def test_windows_console_sets_virtual_terminal_mode_or_falls_back_to_plain_text(
    mode_fails: bool, isolated_root_logger, monkeypatch, mocker, tmp_path
) -> None:
    output = _Terminal()
    monkeypatch.setattr(sys, "stdout", output)
    monkeypatch.setattr("src.logger.LOG_DIR", tmp_path)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    get_handle = mocker.patch("src.logger.GetStdHandle")
    console = get_handle.return_value
    console.GetConsoleMode.return_value = ENABLE_WRAP_AT_EOL_OUTPUT
    if mode_fails:
        console.SetConsoleMode.side_effect = win32_error(87, "SetConsoleMode", "Invalid parameter")

    setup()
    try:
        apply_settings(AdvancedOptionsModel(log_lvl=LogLevels.warning))
        logging.getLogger("d4lf.test").warning("console warning")
        expected = "console warning" if mode_fails else "\x1b[33mconsole warning\x1b[0m"
        assert output.getvalue().splitlines()[-1] == expected
        get_handle.assert_called_once_with(STD_OUTPUT_HANDLE)
        console.GetConsoleMode.assert_called_once_with()
        console.SetConsoleMode.assert_called_once_with(ENABLE_WRAP_AT_EOL_OUTPUT | ENABLE_PROCESSED_OUTPUT | 0x0004)
    finally:
        for handler in isolated_root_logger.handlers:
            handler.close()


def test_is_configured_requires_file_handler(isolated_root_logger) -> None:
    isolated_root_logger.addHandler(_make_handler("D4LF_CONSOLE", logging.INFO))
    assert is_configured() is False

    isolated_root_logger.addHandler(_make_handler("D4LF_FILE", logging.DEBUG))
    assert is_configured() is True


def test_remove_transient_gui_handlers_keeps_file_and_console_output(isolated_root_logger) -> None:
    file_handler = _make_handler("D4LF_FILE", logging.DEBUG)
    console_handler = _make_handler("D4LF_CONSOLE", logging.INFO)
    qt_handler = _make_handler("QT_CONSOLE", logging.INFO)
    startup_buffer = _make_handler("D4LF_STARTUP_BUFFER", logging.DEBUG)
    isolated_root_logger.addHandler(file_handler)
    isolated_root_logger.addHandler(console_handler)
    isolated_root_logger.addHandler(qt_handler)
    isolated_root_logger.addHandler(startup_buffer)

    remove_transient_gui_handlers(isolated_root_logger)

    assert isolated_root_logger.handlers == [file_handler, console_handler]


def _record() -> logging.LogRecord:
    return logging.LogRecord(
        name="src.item.filter.engine",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="item marked junk",
        args=(),
        exc_info=None,
    )


def test_default_gui_log_formatter_hides_technical_information_and_timestamp() -> None:
    assert create_formatter(technical=False, timestamp=False).format(_record()) == "item marked junk"


def test_technical_gui_log_formatter_restores_technical_information() -> None:
    formatted = create_formatter(technical=True, timestamp=False).format(_record())

    assert formatted.endswith(" | INFO | src.item.filter.engine:1 | item marked junk")


def test_timestamp_gui_log_formatter_restores_timestamp() -> None:
    formatted = create_formatter(technical=False, timestamp=True).format(_record())

    assert formatted.endswith(" | item marked junk")
    assert formatted != "item marked junk"


def test_startup_log_buffer_captures_and_consumes_records(isolated_root_logger, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("src.logger.LOG_DIR", tmp_path)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    setup(enable_stdout=False, buffer_startup=True)
    logging.getLogger("d4lf.test").warning("startup warning")
    messages = [record.getMessage() for record in consume_startup_log_records()]
    for handler in isolated_root_logger.handlers:
        handler.close()

    assert messages[0].startswith("Running version v")
    assert messages[-1] == "startup warning"
    assert all(handler.name != "D4LF_STARTUP_BUFFER" for handler in isolated_root_logger.handlers)
    assert consume_startup_log_records() == []
