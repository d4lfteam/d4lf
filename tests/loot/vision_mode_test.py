import logging
import typing
from typing import override

import pytest

if typing.TYPE_CHECKING:
    import tkinter as tk

    from pytest_mock import MockerFixture

import src.loot.vision_mode as vision_mode_module
from src.loot.vision_mode import VisionMode, create_on_ui_thread


class _RecordingMode(VisionMode[str]):
    def __init__(self, root: tk.Toplevel, canvas: tk.Canvas) -> None:
        super().__init__(root, canvas)
        self.events: list[str] = []
        self.fail = False

    @override
    def draw(self, command: str) -> None:
        if self.fail:
            message = "boom"
            raise RuntimeError(message)
        self.events.append(f"draw {command}")

    @override
    def on_tts(self, _: list[str]) -> None:
        self.events.append("tts")

    @override
    def on_stop(self) -> None:
        self.events.append("stop")


@pytest.fixture
def mode(mocker: MockerFixture) -> _RecordingMode:
    return _RecordingMode(mocker.Mock(), mocker.Mock())


def test_restart_resubscribes_and_drains_the_final_clear_without_polling(mode, mocker: MockerFixture) -> None:
    publisher = mocker.patch.object(vision_mode_module, "tts_items")
    publisher.unsubscribe.side_effect = lambda _callback: mode.events.append("unsubscribe")

    mode.start()
    assert mode.running()
    publisher.subscribe.assert_called_once_with(mode.on_tts)
    mode.submit("render")
    mode.submit("clear")
    mode.stop()
    assert not mode.running()
    publisher.unsubscribe.assert_called_once_with(mode.on_tts)
    mode.draw_from_queue()
    assert mode.events == ["unsubscribe", "stop", "draw render", "draw clear"]

    mode.start()
    assert mode.running()
    assert publisher.subscribe.call_count == 2
    mode.canvas.bind.assert_called_once()
    mode.canvas.after.assert_not_called()


def test_clear_waits_for_in_progress_draw(mode, mocker: MockerFixture) -> None:
    callback = mode.canvas.bind.call_args.args[1]

    def draw(command: str) -> None:
        if command == "highlight":
            mode.submit("clear")
            callback(None)
        mode.events.append(command)

    mocker.patch.object(mode, "draw", side_effect=draw)
    mode.submit("highlight")
    mode.canvas.event_generate.assert_called_once_with("<<VisionCommand>>", when="tail")
    callback(None)

    assert mode.events == ["highlight", "clear"]


def test_failed_draw_is_logged_and_does_not_block_later_commands(mode, caplog: pytest.LogCaptureFixture) -> None:
    mode.fail = True
    mode.submit("first")
    with caplog.at_level(logging.ERROR, logger="src.loot.vision_mode"):
        mode.draw_from_queue()

    assert "Error while drawing vision mode overlay" in caplog.text
    assert "boom" in caplog.text
    mode.fail = False
    mode.submit("second")
    mode.draw_from_queue()
    assert mode.events == ["draw second"]


def test_create_on_ui_thread_builds_mode_with_overlay_window(mocker: MockerFixture) -> None:
    root, canvas = mocker.Mock(), mocker.Mock()
    mocker.patch.object(vision_mode_module, "call_on_ui_thread", side_effect=lambda fn: fn())
    parent = mocker.patch.object(vision_mode_module, "get_root").return_value
    create_toplevel = mocker.patch.object(vision_mode_module, "create_overlay_toplevel", return_value=(root, canvas))

    mode = create_on_ui_thread(_RecordingMode)

    create_toplevel.assert_called_once_with(parent)
    assert (mode.root, mode.canvas) == (root, canvas)
