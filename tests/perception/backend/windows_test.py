import logging
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("Windows named-pipe adapter", allow_module_level=True)

import pywintypes

from src.perception.backend import windows


def test_busy_pipe_exits_with_an_explanation(mocker, caplog) -> None:
    mocker.patch.object(windows, "_create_named_pipe", side_effect=pywintypes.error(231, "CreateNamedPipe", "busy"))

    with pytest.raises(SystemExit) as error:
        windows.create_pipe(logging.getLogger(__name__))

    assert error.value.code == 1
    assert "D4LF IS ALREADY RUNNING" in caplog.text
