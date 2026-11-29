import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows named-pipe adapter")

if sys.platform == "win32":
    from src.perception.backend import windows


def test_windows_backend_module_is_only_exercised_on_windows() -> None:
    assert callable(windows.create_pipe)
