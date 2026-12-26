# All overlays share one Tk interpreter and event loop.

import logging
import queue
import threading
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from src.type_aliases import JsonValue

LOGGER = logging.getLogger(__name__)

UiCallback = Callable[[], JsonValue | tk.Misc | None]


@dataclass
class _UiThreadState:
    thread: threading.Thread | None = None
    root: tk.Tk | None = None
    wake: threading.Event | None = None


@dataclass
class _UiCall:
    fn: UiCallback
    done: threading.Event | None = None
    result: JsonValue | tk.Misc | None = None
    error: Exception | None = None


_UI_STATE = _UiThreadState()
_UI_QUEUE: queue.Queue[_UiCall] = queue.Queue()
_UI_READY = threading.Event()
_START_LOCK = threading.Lock()


def _tk_thread_main() -> None:
    root = tk.Tk()
    root.withdraw()
    _UI_STATE.root = root
    wake = threading.Event()
    _UI_STATE.wake = wake

    def _pump_queue() -> None:
        while True:
            try:
                call = _UI_QUEUE.get_nowait()
            except queue.Empty:
                break

            try:
                call.result = call.fn()
            except Exception as exc:
                LOGGER.exception("Shared UI thread callback failed")
                call.error = exc
            finally:
                if call.done is not None:
                    call.done.set()

    # A publisher may hold a lock needed by Tk. Only this notifier waits on Tcl.
    def notify() -> None:
        while wake.wait():
            wake.clear()
            root.after(0, _pump_queue)

    threading.Thread(target=notify, name="d4lf-ui-notifier", daemon=True).start()
    root.after(0, _UI_READY.set)
    root.mainloop()


def ensure_ui_thread() -> None:
    with _START_LOCK:
        if _UI_STATE.thread is None or not _UI_STATE.thread.is_alive():
            _UI_READY.clear()
            _UI_STATE.thread = threading.Thread(target=_tk_thread_main, name="d4lf-ui-thread", daemon=True)
            _UI_STATE.thread.start()
    if not _UI_READY.wait(timeout=5.0):
        msg = "Shared Tk UI thread failed to init"
        raise RuntimeError(msg)


def get_root() -> tk.Tk:
    ensure_ui_thread()
    if _UI_STATE.root is None:
        message = "Shared Tk UI root is unavailable"
        raise RuntimeError(message)
    return _UI_STATE.root


def join_ui_thread() -> None:
    ensure_ui_thread()
    if _UI_STATE.thread is None:
        message = "Shared Tk UI thread is unavailable"
        raise RuntimeError(message)
    _UI_STATE.thread.join()


def _submit(call: _UiCall) -> None:
    ensure_ui_thread()
    wake = _UI_STATE.wake
    if wake is None:
        msg = "Shared Tk notifier unavailable"
        raise RuntimeError(msg)
    _UI_QUEUE.put(call)
    wake.set()


def call_on_ui_thread(fn: UiCallback) -> JsonValue | tk.Misc | None:
    if threading.current_thread() is _UI_STATE.thread:
        return fn()
    done = threading.Event()
    call = _UiCall(fn, done)
    _submit(call)
    done.wait()
    if call.error is not None:
        raise call.error
    return call.result


def post_to_ui_thread(fn: UiCallback) -> None:
    _submit(_UiCall(fn))


def is_alive(w: tk.Misc | None, mapped: bool = False) -> bool:
    return w is not None and bool(w.winfo_exists()) and (not mapped or bool(w.winfo_ismapped()))


def create_overlay_toplevel(parent: tk.Misc) -> tuple[tk.Toplevel, tk.Canvas]:
    root = tk.Toplevel(parent)
    root.overrideredirect(boolean=True)
    root.attributes("-topmost", 1)
    root.attributes("-transparentcolor", "white")
    root.attributes("-alpha", 1.0)
    canvas = tk.Canvas(root, bg="white", highlightthickness=0)
    canvas.pack(fill=tk.BOTH, expand=True)
    return root, canvas
