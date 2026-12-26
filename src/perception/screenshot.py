import logging
import pathlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import BoundedSemaphore
from typing import TYPE_CHECKING

import cv2

from src.logger import LOG_DIR
from src.perception.capture.core import Cam

if TYPE_CHECKING:
    import numpy as np

GRAYSCALE_DIMENSIONS = 2
LOGGER = logging.getLogger(__name__)


def screenshot(
    name: str = "screenshot",
    path: str = str(LOG_DIR / "screenshots"),
    img: np.ndarray | None = None,
    overwrite: bool = True,
    timestamp: bool = True,
) -> None:
    img = img if img is not None else Cam().grab()
    pathlib.Path(path).mkdir(exist_ok=True, parents=True)
    suffix = "_" + datetime.now(tz=None).strftime("%Y%m%d_%H%M%S.%f") if timestamp else ""  # ruff:ignore[DTZ005]
    file_path = pathlib.Path(path) / f"{name}{suffix}.png"

    if file_path.exists() and not overwrite:
        LOGGER.warning(f"{name} already exists, not overwriting because overwrite is set to False.")
        return
    if file_path.exists():
        LOGGER.warning(f"{name} already exists, overwriting.")
    if not cv2.imwrite(str(file_path), img[..., :3] if img.ndim != GRAYSCALE_DIMENSIONS else img):
        msg = f"Could not write {file_path}"
        raise OSError(msg)
    LOGGER.debug(f"Saved screenshot: {file_path}")


_WRITER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Screenshot")
_PENDING = BoundedSemaphore(2)


def save_diagnostic(name: str, img: np.ndarray) -> None:
    def write() -> None:
        try:
            screenshot(name, img=img)
        except Exception:
            LOGGER.exception("Failed to save diagnostic screenshot %s", name)
        finally:
            _PENDING.release()

    if not _PENDING.acquire(blocking=False):
        LOGGER.warning("Skipping %s screenshot while writer is busy", name)
        return
    try:
        _WRITER.submit(write)
    except RuntimeError:
        _PENDING.release()
        LOGGER.exception("Screenshot writer unavailable")
