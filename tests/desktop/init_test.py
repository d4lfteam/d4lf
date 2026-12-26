import sys

import pytest

if sys.platform != "win32":
    pytest.skip("Windows-only: shared UI thread requires a non-main-thread Tk root", allow_module_level=True)

from src import desktop


def test_call_on_ui_thread_returns_callback_result() -> None:
    assert desktop.call_on_ui_thread(lambda: "ok") == "ok"
