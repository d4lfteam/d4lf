import logging
import threading

from src.desktop import call_on_ui_thread, get_root, is_alive, post_to_ui_thread
from src.paragon.data import load_builds
from src.paragon.overlay.contracts import PARAGON_SLOT
from src.paragon.overlay.core import OverlayCoreMixin
from src.paragon.overlay.grid import OverlayGridMixin
from src.paragon.overlay.lifecycle import OverlayLifecycleMixin
from src.paragon.overlay.popup import OverlayPopupMixin
from src.paragon.overlay.popup_build import OverlayPopupBuildMixin
from src.paragon.overlay.ui import OverlayUIMixin

LOGGER = logging.getLogger(__name__)


class ParagonOverlay(
    OverlayCoreMixin, OverlayUIMixin, OverlayPopupMixin, OverlayPopupBuildMixin, OverlayGridMixin, OverlayLifecycleMixin
):
    pass


def run_paragon_overlay() -> None:
    if not (builds := load_builds()):
        LOGGER.warning("No Paragon data found in loaded profiles.")
        return

    closed = threading.Event()
    call_on_ui_thread(lambda: PARAGON_SLOT.set(ParagonOverlay(get_root(), builds, on_close=closed.set)))
    # The caller uses the worker's lifetime to tell whether the overlay session is open.
    closed.wait()


def request_close() -> None:
    if overlay := PARAGON_SLOT.get():
        post_to_ui_thread(lambda: overlay.close() if is_alive(overlay) else None)
