import importlib
import sys
from types import ModuleType

import pytest


class PipeError(Exception):
    pass


@pytest.fixture
def pipe(monkeypatch, mocker):
    for name in ("win32file", "win32pipe", "win32security"):
        monkeypatch.setitem(sys.modules, name, mocker.MagicMock())
    pywintypes = ModuleType("pywintypes")
    pywintypes.__dict__.update(error=PipeError, HANDLEType=int)
    monkeypatch.setitem(sys.modules, "pywintypes", pywintypes)
    monkeypatch.delitem(sys.modules, "src.perception.pipe", raising=False)
    yield importlib.import_module("src.perception.pipe")
    monkeypatch.delitem(sys.modules, "src.perception.pipe", raising=False)


def test_busy_pipe_exits_with_an_explanation(pipe, caplog) -> None:
    pipe.win32pipe.CreateNamedPipe.side_effect = PipeError(231, "CreateNamedPipe", "busy")

    with pytest.raises(SystemExit) as error:
        pipe.create_pipe()

    assert error.value.code == 1
    assert "D4LF IS ALREADY RUNNING" in caplog.text


def test_reads_messages_and_waits_for_a_new_client_after_disconnect_or_error(pipe, mocker) -> None:
    first, second = mocker.MagicMock(), mocker.MagicMock()
    stop = PipeError(5, "CreateNamedPipe", "denied")
    pipe.win32pipe.CreateNamedPipe.side_effect = [first, second, stop]
    pipe.win32pipe.PeekNamedPipe.return_value = (b"", 0, 9)
    # Every message is announced by an empty read before its payload is fetched.
    payloads = [b"R\x00ING\x00", b"\x00", b"DISCONNECTED", PipeError(109, "ReadFile", "broken pipe")]
    reads = [
        read for payload in payloads for read in ((0, b""), payload if isinstance(payload, Exception) else (0, payload))
    ]
    pipe.win32file.ReadFile.side_effect = reads
    publish, connected = mocker.Mock(), mocker.Mock()

    with pytest.raises(PipeError, match="denied"):
        pipe.read_pipe(publish, connected)

    publish.assert_called_once_with("RING")
    assert [call.args[0] for call in connected.call_args_list] == [True, False, True, False]
    first.Close.assert_called_once_with()
    second.Close.assert_called_once_with()
