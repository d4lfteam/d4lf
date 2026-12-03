import logging
import time
from typing import TYPE_CHECKING

from src.perception import run_until_condition
from src.settings.hotkeys import send

if TYPE_CHECKING:
    import numpy as np

    from src.perception import SearchArgs


LOGGER = logging.getLogger(__name__)


class Menu:
    menu_name: str
    is_open_search_args: SearchArgs
    open_hotkey: str = ""
    delay: float = 0

    def open(self) -> bool:
        if self.is_open():
            LOGGER.debug(f"{self.menu_name} already open")
            return True
        LOGGER.debug(f"Opening {self.menu_name} using hotkey {self.open_hotkey}")
        send(self.open_hotkey)
        return self.wait_until_open()

    def is_open(self, img: np.ndarray | None = None) -> bool:
        return self.is_open_search_args.detect(img).success

    def wait_until_open(self, timeout: float = 10) -> bool:
        _, success = run_until_condition(self.is_open, lambda res: res, timeout)
        if not success:
            LOGGER.warning(f"Could not find {self.menu_name} after {timeout} seconds")
        time.sleep(self.delay)
        return success
