import logging
import queue
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from src.desktop import call_on_ui_thread, create_overlay_toplevel, get_root, post_to_ui_thread
from src.perception import Publisher

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable

LOGGER = logging.getLogger(__name__)


class VisionMode[C](ABC):
    def __init__(self, root: tk.Toplevel, canvas: tk.Canvas) -> None:
        self.root = root
        self.canvas = canvas
        self.is_running = False
        self._queue: queue.Queue[C] = queue.Queue()
        self._draw_pending = False

    def _start_drawing(self) -> None:
        if not self._draw_pending:
            self.draw_from_queue()

    def submit(self, command: C) -> None:
        self._queue.put(command)

    def draw_from_queue(self) -> None:
        try:
            self.draw(self._queue.get_nowait())
        except queue.Empty:
            pass
        except Exception:
            LOGGER.exception("Error while drawing vision mode overlay")
        finally:
            # Stop can leave a final clear command behind a pending render.
            self._draw_pending = self.is_running or not self._queue.empty()
            if self._draw_pending:
                self.canvas.after(10, self.draw_from_queue)

    @abstractmethod
    def draw(self, command: C) -> None: ...

    @abstractmethod
    def on_tts(self, _: list[str], /) -> None: ...

    @abstractmethod
    def on_stop(self) -> None:
        pass

    def start(self) -> None:
        LOGGER.info("Starting Vision Mode")
        Publisher().subscribe_item(self.on_tts)
        self.is_running = True
        post_to_ui_thread(self._start_drawing)

    def stop(self) -> None:
        LOGGER.info("Stopping Vision Mode")
        self.on_stop()
        Publisher().unsubscribe_item(self.on_tts)
        self.is_running = False

    def running(self) -> bool:
        return self.is_running


def create_on_ui_thread[M](create: Callable[[tk.Toplevel, tk.Canvas], M]) -> M:
    modes: list[M] = []

    def _build_ui() -> None:
        root, canvas = create_overlay_toplevel(get_root())
        modes.append(create(root, canvas))

    # Widget creation and every subsequent Tk call must happen on the shared UI thread.
    call_on_ui_thread(_build_ui)
    return modes[0]
