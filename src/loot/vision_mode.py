import logging
import queue
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from src.desktop import call_on_ui_thread, create_overlay_toplevel, get_root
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
        self._draining = False
        self._queue: queue.Queue[C] = queue.Queue()
        # Tk drops virtual events until the canvas has a native window, even when withdrawn.
        self.canvas.winfo_id()
        self.canvas.bind("<<VisionCommand>>", lambda _event: self.draw_from_queue())

    def submit(self, command: C) -> None:
        self._queue.put(command)
        self.canvas.event_generate("<<VisionCommand>>", when="tail")

    def draw_from_queue(self) -> None:
        # Tk can dispatch another command during root.update() inside a draw.
        if self._draining:
            return
        self._draining = True
        try:
            self._drain_queue()
        finally:
            self._draining = False

    def _drain_queue(self) -> None:
        while True:
            try:
                command = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                self.draw(command)
            except Exception:
                LOGGER.exception("Error while drawing vision mode overlay")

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

    def stop(self) -> None:
        LOGGER.info("Stopping Vision Mode")
        # Unsubscribing waits for any in-flight TTS callback before we stop its workers.
        Publisher().unsubscribe_item(self.on_tts)
        self.on_stop()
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
