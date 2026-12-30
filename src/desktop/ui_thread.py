# All overlays share one Tk interpreter and event loop.

import logging
import queue
import threading
import tkinter as tk
from concurrent.futures import Future
from typing import TYPE_CHECKING

from src.singleton import singleton

if TYPE_CHECKING:
    from collections.abc import Callable

LOGGER = logging.getLogger(__name__)


@singleton
class _UiThread:
    root: tk.Tk

    def __init__(self) -> None:
        self._calls: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._wake = threading.Event()
        self._ready = threading.Event()
        self.thread = threading.Thread(target=self._run, name="d4lf-ui-thread", daemon=True)
        self.thread.start()
        if not self._ready.wait(timeout=5.0):
            msg = "Shared Tk UI thread failed to init"
            raise RuntimeError(msg)

    def submit(self, call: Callable[[], None]) -> None:
        self._calls.put(call)
        self._wake.set()

    def _run(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        threading.Thread(target=self._notify, name="d4lf-ui-notifier", daemon=True).start()
        self.root.after(0, self._ready.set)
        self.root.mainloop()

    # A publisher may hold a lock needed by Tk. Only this notifier waits on Tcl.
    def _notify(self) -> None:
        while self._wake.wait():
            self._wake.clear()
            self.root.after(0, self._pump)

    def _pump(self) -> None:
        while not self._calls.empty():
            self._calls.get()()


def get_root() -> tk.Tk:
    return _UiThread().root


def join_ui_thread() -> None:
    _UiThread().thread.join()


def call_on_ui_thread[T](fn: Callable[[], T]) -> T:
    ui = _UiThread()
    if threading.current_thread() is ui.thread:
        return fn()
    future: Future[T] = Future()

    def run() -> None:
        try:
            future.set_result(fn())
        except Exception as error:
            LOGGER.exception("Shared UI thread callback failed")
            future.set_exception(error)

    ui.submit(run)
    return future.result()


def post_to_ui_thread(fn: Callable[[], None]) -> None:
    def run() -> None:
        try:
            fn()
        except Exception:
            LOGGER.exception("Shared UI thread callback failed")

    _UiThread().submit(run)


def create_overlay_toplevel(parent: tk.Misc) -> tuple[tk.Toplevel, tk.Canvas]:
    root = tk.Toplevel(parent)
    root.overrideredirect(boolean=True)
    root.attributes("-topmost", 1)
    root.attributes("-transparentcolor", "white")
    root.attributes("-alpha", 1.0)
    canvas = tk.Canvas(root, bg="white", highlightthickness=0)
    canvas.pack(fill=tk.BOTH, expand=True)
    return root, canvas
