import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import BoundedSemaphore
from typing import TYPE_CHECKING

import cv2

from src.logger import LOG_DIR

if TYPE_CHECKING:
    import numpy as np

LOGGER = logging.getLogger(__name__)
SCREENSHOT_DIR = LOG_DIR / "screenshots"
_WRITER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Screenshot")
_PENDING = BoundedSemaphore(2)


def screenshot(name: str, img: np.ndarray) -> None:
    SCREENSHOT_DIR.mkdir(exist_ok=True, parents=True)
    timestamp = datetime.now(tz=None).strftime("%Y%m%d_%H%M%S.%f")  # ruff:ignore[DTZ005]
    file_path = SCREENSHOT_DIR / f"{name}_{timestamp}.png"
    if not cv2.imwrite(str(file_path), img[..., :3]):
        msg = f"Could not write {file_path}"
        raise OSError(msg)
    LOGGER.debug(f"Saved screenshot: {file_path}")


def save_diagnostic(name: str, img: np.ndarray) -> None:
    def write() -> None:
        try:
            screenshot(name, img)
        except Exception:
            LOGGER.exception("Failed to save diagnostic screenshot %s", name)
        finally:
            _PENDING.release()

    if not _PENDING.acquire(blocking=False):
        LOGGER.warning("Skipping %s screenshot while writer is busy", name)
        return
    _WRITER.submit(write)
