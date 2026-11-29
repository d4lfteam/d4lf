import logging
import logging.handlers
import sys
import threading
from datetime import UTC, datetime
from typing import TYPE_CHECKING, ClassVar, override

from src import __version__
from src.settings import BASE_DIR

if sys.platform == "win32":
    from pywintypes import error as win32_error
    from win32console import ENABLE_PROCESSED_OUTPUT, STD_OUTPUT_HANDLE, GetStdHandle

if TYPE_CHECKING:
    from src.settings import AdvancedOptionsModel

for _library in ("httpcore2", "httpx2", "selenium", "urllib3"):
    logging.getLogger(_library).setLevel(logging.WARNING)

LOGGER = logging.getLogger(__name__)

LOG_DIR = BASE_DIR / "logs"
PERSISTENT_GUI_HANDLER_NAMES = frozenset({"D4LF_FILE", "D4LF_CONSOLE"})
# Holds records logged before the GUI console exists; detached and drained by consume_startup_log_records.
_STARTUP_BUFFER = logging.handlers.BufferingHandler(capacity=sys.maxsize)
_STARTUP_BUFFER.set_name("D4LF_STARTUP_BUFFER")


class ColoredFormatter(logging.Formatter):
    COLORS: ClassVar[dict[str, str]] = {
        "DEBUG": "\x1b[96m",
        "INFO": "\x1b[32m",
        "WARNING": "\x1b[33m",
        "ERROR": "\x1b[31m",
        "CRITICAL": "\x1b[35m\x1b[43m",
    }

    @override
    def format(self, record: logging.LogRecord) -> str:
        log_message = super().format(record)
        color = self.COLORS.get(record.levelname)
        return f"{color}{log_message}\x1b[0m" if color is not None else log_message


def _console_supports_color() -> bool:
    if sys.stdout is None or not sys.stdout.isatty():
        return False
    if sys.platform != "win32":
        return True
    try:
        console = GetStdHandle(STD_OUTPUT_HANDLE)
        if console is None:
            return False
        enable_virtual_terminal_processing = 0x0004
        mode = console.GetConsoleMode()
        console.SetConsoleMode(mode | ENABLE_PROCESSED_OUTPUT | enable_virtual_terminal_processing)
    except win32_error:
        return False
    return True


def create_formatter(colored: bool = False, technical: bool = False, timestamp: bool = False) -> logging.Formatter:
    parts = []
    if timestamp:
        parts.append("%(asctime)s")
    if technical:
        parts.extend(["%(threadName)s", "%(levelname)s", "%(name)s:%(lineno)d"])

    fmt = " | ".join(parts) + " | %(message)s" if parts else "%(message)s"
    return ColoredFormatter(fmt) if colored else logging.Formatter(fmt)


def apply_settings(advanced_options: AdvancedOptionsModel) -> None:
    """Apply the configured level and format to every root handler except the log file."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    for handler in root_logger.handlers:
        if handler.name != "D4LF_FILE":
            colored = handler.name != "D4LF_CONSOLE" or isinstance(handler.formatter, ColoredFormatter)
            handler.setLevel(advanced_options.log_lvl.value.upper())
            handler.setFormatter(
                create_formatter(
                    colored=colored,
                    technical=advanced_options.technical_log_info,
                    timestamp=advanced_options.log_timestamp,
                )
            )


def is_configured() -> bool:
    """Return whether persistent file logging is active."""
    return any(handler.name == "D4LF_FILE" for handler in logging.getLogger().handlers)


def remove_transient_gui_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if handler.name not in PERSISTENT_GUI_HANDLER_NAMES:
            logger.removeHandler(handler)


def setup(
    log_level: str = "DEBUG",
    *,
    enable_stdout: bool = True,
    technical: bool = False,
    timestamp: bool = False,
    buffer_startup: bool = False,
) -> None:
    LOG_DIR.mkdir(exist_ok=True)

    first_setup = not is_configured()
    logger = logging.getLogger()
    threading.excepthook = _log_unhandled_exceptions
    if buffer_startup and _STARTUP_BUFFER not in logger.handlers:
        _STARTUP_BUFFER.setLevel(logging.DEBUG)
        logger.addHandler(_STARTUP_BUFFER)

    # File handler: Always DEBUG level and always includes technical info
    log_timestamp = datetime.now(tz=UTC).strftime("%Y_%m_%d_%H_%M_%S")
    rotating_handler = logging.handlers.RotatingFileHandler(
        LOG_DIR / f"log_{log_timestamp}.log", mode="a", maxBytes=10 * 1024**2, backupCount=1000, encoding="utf8"
    )
    rotating_handler.set_name("D4LF_FILE")
    rotating_handler.setLevel(logging.DEBUG)
    rotating_handler.setFormatter(create_formatter(colored=False, technical=True, timestamp=True))
    logger.addHandler(rotating_handler)

    # create StreamHandler for console output (optional)
    if enable_stdout:
        stream_handler = logging.StreamHandler(stream=sys.stdout)
        stream_handler.set_name("D4LF_CONSOLE")
        stream_handler.setLevel(log_level.upper())
        stream_handler.setFormatter(
            create_formatter(colored=_console_supports_color(), technical=technical, timestamp=timestamp)
        )
        logger.addHandler(stream_handler)

    # Set default log level for root logger
    logger.setLevel("DEBUG")

    if first_setup:
        LOGGER.info(f"Running version v{__version__}")

    # Clean up old log files
    clean_up_old_log_files()


def consume_startup_log_records() -> list[logging.LogRecord]:
    logging.getLogger().removeHandler(_STARTUP_BUFFER)
    records = _STARTUP_BUFFER.buffer.copy()
    _STARTUP_BUFFER.buffer.clear()
    return records


def clean_up_old_log_files() -> None:
    max_to_keep = 10

    files = [f for f in LOG_DIR.iterdir() if f.is_file() and f.name.startswith("log_")]
    sorted_files = sorted(files, key=lambda f: f.stat().st_mtime)  # Oldest first
    files_to_delete = sorted_files[:-max_to_keep] if len(sorted_files) > max_to_keep else []

    for file in files_to_delete:
        file.unlink()
        LOGGER.debug(f"Cleaned up old log file: {file}")


def _log_unhandled_exceptions(args: threading.ExceptHookArgs) -> None:
    if args.exc_value is None or isinstance(args.exc_value, SystemExit):
        return
    thread_name = args.thread.name if args.thread is not None else "unknown"
    LOGGER.critical(
        "Unhandled exception caused by thread '%s'",
        thread_name,
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )
