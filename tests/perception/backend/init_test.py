import sys

from src.perception import backend
from src.perception.backend import noop


def test_backend_interface_uses_the_noop_adapter_outside_windows() -> None:
    assert callable(backend.create_pipe)
    if sys.platform != "win32":
        assert backend.read_pipe is noop.read_pipe
