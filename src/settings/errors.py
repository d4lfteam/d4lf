import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from src.settings.constants import BASE_DIR

if TYPE_CHECKING:
    from pathlib import Path

    from src.type_aliases import JsonValue

LOGGER = logging.getLogger("src.settings.loader")


class SettingsLoadError(RuntimeError):
    def __init__(self, config_path: Path, error: Exception) -> None:
        self.config_path = config_path
        self.log_path = BASE_DIR / "logs"
        self.original = error
        super().__init__(f"Unable to load settings from {config_path}: {error}")


ConfigLoadErrorListener = Callable[[SettingsLoadError], None]


def log_load_error(error: SettingsLoadError) -> None:
    LOGGER.error("Failed to load settings from %s", error.config_path, exc_info=error.original)


def make_cleanup_record(logger: logging.Logger, message: str, args: tuple[JsonValue, ...]) -> logging.LogRecord:
    path_name, line_number, _, _ = logger.findCaller(stacklevel=3)
    return logger.makeRecord(logger.name, logging.WARNING, path_name, line_number, message, args, None)
