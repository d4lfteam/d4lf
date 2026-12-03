import logging
import queue

import pytest

from src.perception.backend import noop


def test_noop_backend_rejects_named_pipe_creation() -> None:
    with pytest.raises(RuntimeError, match="only supported on Windows"):
        noop.create_pipe(logging.getLogger(__name__))


def test_noop_backend_does_not_start_threads() -> None:
    noop.read_pipe(
        lambda: pytest.fail("noop must not create pipes"),
        queue.Queue(),
        logging.getLogger(__name__),
        lambda _connected: None,
    )
    noop.start_connection(lambda: None, lambda: None, logging.getLogger(__name__))
