import logging
import typing
from typing import override

if typing.TYPE_CHECKING:
    import tkinter as tk

    import pytest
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


def test_start_subscribes_to_item_events(monkeypatch, mocker: MockerFixture) -> None:
    publisher = mocker.Mock()
    monkeypatch.setattr(vision_mode_module, "Publisher", mocker.Mock(return_value=publisher))
    mode = _RecordingMode(mocker.Mock(), mocker.Mock())

    mode.start()

    assert mode.running()
    publisher.subscribe_item.assert_called_once_with(mode.on_tts)


def test_stop_unsubscribes_before_cleanup(monkeypatch, mocker: MockerFixture) -> None:
    publisher = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), mocker.Mock())
    publisher.unsubscribe_item.side_effect = lambda _callback: mode.events.append("unsubscribe")
    monkeypatch.setattr(vision_mode_module, "Publisher", mocker.Mock(return_value=publisher))
    mode.start()

    mode.stop()

    assert not mode.running()
    assert mode.events == ["unsubscribe", "stop"]
    publisher.unsubscribe_item.assert_called_once_with(mode.on_tts)

    mode.start()
    assert mode.running()
    assert publisher.subscribe_item.call_count == 2


def test_draw_from_queue_draws_submitted_commands_in_order(mocker: MockerFixture) -> None:
    canvas = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), canvas)

    mode.submit("first")
    mode.submit("second")
    canvas.event_generate.assert_called_with("<<VisionCommand>>", when="tail")
    callback = canvas.bind.call_args.args[1]
    callback(None)

    assert mode.events == ["draw first", "draw second"]
    canvas.after.assert_not_called()


def test_clear_waits_for_in_progress_draw(mocker: MockerFixture) -> None:
    canvas = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), canvas)
    callback = canvas.bind.call_args.args[1]

    def draw(command: str) -> None:
        if command == "highlight":
            mode.submit("clear")
            callback(None)
        mode.events.append(command)

    mocker.patch.object(mode, "draw", side_effect=draw)
    mode.submit("highlight")
    callback(None)

    assert mode.events == ["highlight", "clear"]


def test_draw_from_queue_logs_when_drawing_fails(caplog: pytest.LogCaptureFixture, mocker: MockerFixture) -> None:
    canvas = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), canvas)
    mode.is_running = True
    mode.fail = True
    mode.submit("first")

    with caplog.at_level(logging.ERROR, logger="src.loot.vision_mode"):
        mode.draw_from_queue()

    canvas.after.assert_not_called()
    assert "Error while drawing vision mode overlay" in caplog.text
    assert "boom" in caplog.text


def test_stopped_mode_does_not_reschedule_an_empty_queue(mocker: MockerFixture) -> None:
    canvas = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), canvas)

    mode.draw_from_queue()

    canvas.after.assert_not_called()
    assert mode.events == []


def test_create_on_ui_thread_builds_mode_with_overlay_window_without_polling(
    monkeypatch, mocker: MockerFixture
) -> None:
    root, canvas, parent = mocker.Mock(), mocker.Mock(), mocker.Mock()
    create_overlay_toplevel = mocker.Mock(return_value=(root, canvas))
    monkeypatch.setattr(vision_mode_module, "call_on_ui_thread", lambda fn: fn())
    monkeypatch.setattr(vision_mode_module, "create_overlay_toplevel", create_overlay_toplevel)
    monkeypatch.setattr(vision_mode_module, "get_root", mocker.Mock(return_value=parent))

    mode = create_on_ui_thread(_RecordingMode)

    create_overlay_toplevel.assert_called_once_with(parent)
    assert mode.root is root
    assert mode.canvas is canvas
    canvas.after.assert_not_called()


def test_restart_keeps_one_tk_loop_and_drains_final_clear(mocker: MockerFixture) -> None:
    mocker.patch.object(vision_mode_module, "Publisher")
    canvas = mocker.Mock()
    mode = _RecordingMode(mocker.Mock(), canvas)
    mode.start()
    mode.stop()
    mode.start()
    canvas.after.assert_not_called()
    mode.submit("render")
    mode.submit("clear")
    mode.stop()
    mode.draw_from_queue()
    assert mode.events[-2:] == ["draw render", "draw clear"]
    mode.start()
    canvas.bind.assert_called_once()
    canvas.after.assert_not_called()
