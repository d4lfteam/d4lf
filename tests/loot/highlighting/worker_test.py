import time
import typing
from threading import Event, Thread
from types import SimpleNamespace
from typing import override

import numpy as np
import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

import src.loot.highlighting.worker as worker_module
import src.perception
from src.automation import SlotGrid
from src.game_data import ItemRarity, ItemType
from src.item import FilterResult, Item, MatchedFilter
from src.loot.highlighting.overlay import ClearCommand, HighlightingVisionMode, OverlayCommand
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.loot.highlighting.worker import CancellationRequestedError, HighlightingWorker, check_for_thread_cancellation
from src.perception import DescrDetection, LocatorResult, TemplateMatch

CENTERS = np.array([[0, 0]])


class _RecordingOverlay(HighlightingVisionMode):
    def __init__(self, item: Item | None, mocker: MockerFixture) -> None:
        super().__init__(mocker.Mock(), mocker.Mock(), 4, (0, 0), CENTERS, CENTERS)
        self.current_item = item
        self.drawn: list[OverlayCommand] = []

    @override
    def draw(self, command: OverlayCommand) -> None:
        self.drawn.append(command)
        if isinstance(command, ClearCommand):
            command.done.set()

    def drain(self) -> None:
        for _ in range(10):
            self.draw_from_queue()

    def drain_later(self, delay_seconds: float) -> None:
        def drain() -> None:
            time.sleep(delay_seconds)
            for _ in range(100):
                self.draw_from_queue()
                time.sleep(0.01)

        Thread(target=drain, daemon=True).start()


def test_cancellation_check_raises_for_set_event() -> None:
    event = Event()
    event.set()
    with pytest.raises(CancellationRequestedError):
        check_for_thread_cancellation(event)


def test_unparsed_tts_keeps_existing_item_overlay(monkeypatch, mocker: MockerFixture) -> None:
    item = Item(name="gohrs_devastating_grips")
    overlay = _RecordingOverlay(item, mocker)
    monkeypatch.setattr(worker_module, "capture", mocker.Mock())
    monkeypatch.setattr(src.perception, "read_latest_item", lambda: None)

    HighlightingWorker(overlay, CENTERS, CENTERS).on_tts([])
    overlay.drain()

    assert overlay.current_item is item
    assert overlay.drawn == []


@pytest.mark.parametrize(
    ("filter_result", "should_queue_match"),
    [(FilterResult(False, [], skipped=True), False), (FilterResult(True, [MatchedFilter("Mythic Sigil")]), True)],
)
def test_filter_result_submits_only_normal_highlighting_results(
    monkeypatch, filter_result, should_queue_match, mocker: MockerFixture
) -> None:
    item = Item(name="helm", item_type=ItemType.Sigil, rarity=ItemRarity.Mythic if should_queue_match else None)
    overlay = _RecordingOverlay(item, mocker)
    cleared = Event()
    cleared.set()
    monkeypatch.setattr(overlay, "clear", lambda: cleared)

    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    detection = DescrDetection(found=True, cropped_descr=frame, crop_roi=[0, 0, 10, 10])
    monkeypatch.setattr(worker_module, "pointer_position", lambda: (0, 0))
    monkeypatch.setattr(worker_module, "monitor_to_window", lambda position: position)
    monkeypatch.setattr(worker_module, "capture", lambda *_args, **_kwargs: frame)
    monkeypatch.setattr(worker_module, "find_descr_with_diagnostics", lambda *_args: detection)
    monkeypatch.setattr(worker_module, "confirmation_crop", lambda *_args: frame)
    monkeypatch.setattr(worker_module, "compare_histograms", lambda *_args: 1.0)
    monkeypatch.setattr(worker_module, "is_ignored_item", lambda _item: False)
    monkeypatch.setattr(worker_module, "Filter", lambda: SimpleNamespace(should_keep=lambda _item: filter_result))
    monkeypatch.setattr(worker_module, "Thread", lambda *_args, **_kwargs: SimpleNamespace(start=lambda: None))

    HighlightingWorker(overlay, CENTERS, CENTERS).evaluate_item_and_queue_draw(item, Event())
    overlay.drain()

    assert [type(command) for command in overlay.drawn] == ([RenderCommand] if should_queue_match else [])


def _stop_at_detection(monkeypatch, overlay: _RecordingOverlay) -> list[list[str]]:
    drawn_at_detection: list[list[str]] = []
    monkeypatch.setattr(worker_module, "pointer_position", lambda: (0, 0))
    monkeypatch.setattr(worker_module, "monitor_to_window", lambda position: position)
    monkeypatch.setattr(worker_module, "capture", lambda *_args, **_kwargs: np.zeros((10, 10, 4), np.uint8))

    def find_descr_stub(*_args):
        drawn_at_detection.append([type(command).__name__ for command in overlay.drawn])
        raise CancellationRequestedError

    monkeypatch.setattr(worker_module, "find_descr_with_diagnostics", find_descr_stub)
    return drawn_at_detection


def test_detection_waits_for_own_clear_behind_pending_match_draw(monkeypatch, mocker: MockerFixture) -> None:
    item = Item(name="helm")
    overlay = _RecordingOverlay(item, mocker)
    overlay.submit(RenderCommand(item, (0, 0, 10, 10), FilterEvaluation(FilterOutcome.MATCH, FilterResult(True, []))))
    drawn_at_detection = _stop_at_detection(monkeypatch, overlay)
    worker = HighlightingWorker(overlay, CENTERS, CENTERS)

    thread = Thread(target=worker.evaluate_item_and_queue_draw, args=(item, Event()), daemon=True)
    thread.start()
    overlay.drain_later(0.2)
    thread.join(timeout=2)

    assert not thread.is_alive()
    assert drawn_at_detection == [["RenderCommand", "ClearCommand"]]


def test_cancellation_ends_thread_waiting_for_clear(monkeypatch, mocker: MockerFixture) -> None:
    item = Item(name="helm")
    overlay = _RecordingOverlay(item, mocker)
    drawn_at_detection = _stop_at_detection(monkeypatch, overlay)
    worker = HighlightingWorker(overlay, CENTERS, CENTERS)
    monkeypatch.setattr(src.perception, "read_latest_item", lambda: item)
    worker.on_tts([])
    thread = worker._evaluation.thread
    assert thread is not None
    thread.join(timeout=0.3)
    assert thread.is_alive()

    stopper = Thread(target=worker.stop, daemon=True)
    stopper.start()
    stopper.join(timeout=1)

    assert not stopper.is_alive()
    assert not thread.is_alive()
    assert drawn_at_detection == []


def test_visibility_poll_reuses_unchanged_regions_and_clears_after_redetection(mocker: MockerFixture) -> None:
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    detection = DescrDetection(
        found=True,
        top_left_match=TemplateMatch(center=(5, 5), name="border", region=[0, 0, 10, 10], score=1.0),
        separator_match=TemplateMatch(center=(10, 20), name="separator", region=[0, 18, 20, 4], score=1.0),
    )
    strip = (320, 0, 100, 100)
    mocker.patch.object(worker_module, "tooltip_region", return_value=strip)
    presence = worker_module._TooltipPresence(frame, detection, strip)
    changed_background = frame.copy()
    changed_background[90, 90] = 255
    moved_tooltip = frame.copy()
    moved_tooltip[5, 5] = 255
    gone = moved_tooltip.copy()
    gone[20, 10] = 255
    capture = mocker.patch.object(
        worker_module,
        "capture",
        side_effect=[frame, changed_background, moved_tooltip, moved_tooltip, moved_tooltip, gone, gone],
    )
    detect = mocker.patch.object(
        worker_module, "find_descr_with_diagnostics", side_effect=[detection, DescrDetection(found=False)]
    )
    overlay = _RecordingOverlay(None, mocker)
    clear = mocker.spy(overlay, "clear")
    cancel = Event()
    mocker.patch.object(cancel, "wait", return_value=False)
    anchor = (10, 10)

    HighlightingWorker(overlay, CENTERS, CENTERS).check_for_item_still_selected(anchor, presence, cancel)

    assert capture.call_count == 7
    assert capture.call_args_list[0].kwargs["region"] == (320, 0, 20, 22)
    assert capture.call_args_list[-1].kwargs["region"] == strip
    assert [
        call.args[0] is expected for call, expected in zip(detect.call_args_list, (moved_tooltip, gone), strict=True)
    ] == [True, True]
    assert all(call.args[1] == anchor for call in detect.call_args_list)
    clear.assert_called_once()


def test_missing_tooltip_retry_waits_on_cancellation(mocker: MockerFixture) -> None:
    item = Item(name="helm")
    overlay = _RecordingOverlay(item, mocker)
    cleared = Event()
    cleared.set()
    mocker.patch.object(overlay, "clear", return_value=cleared)
    mocker.patch.object(worker_module, "pointer_position", return_value=(0, 0))
    mocker.patch.object(worker_module, "monitor_to_window", return_value=(0, 0))
    mocker.patch.object(worker_module, "capture")
    detect = mocker.patch.object(worker_module, "find_descr_with_diagnostics", return_value=DescrDetection(found=False))
    cancel = Event()
    wait = mocker.patch.object(cancel, "wait", side_effect=lambda _: cancel.set())

    HighlightingWorker(overlay, CENTERS, CENTERS).evaluate_item_and_queue_draw(item, cancel)

    wait.assert_called_once()
    detect.assert_called_once()


def test_repeat_tooltip_verifies_fresh_frame_and_rechecks_changed_matches(mocker: MockerFixture) -> None:
    item = Item(name="helm", item_type=ItemType.Helm)
    overlay = _RecordingOverlay(item, mocker)
    cleared = Event()
    cleared.set()
    mocker.patch.object(overlay, "clear", return_value=cleared)
    mocker.patch.object(worker_module, "pointer_position", return_value=(0, 0))
    mocker.patch.object(worker_module, "monitor_to_window", return_value=(0, 0))
    mocker.patch.object(worker_module, "Thread")
    frame = np.zeros((10, 10, 4), np.uint8)
    capture = mocker.patch.object(worker_module, "capture", side_effect=lambda **_: frame.copy())
    detect = mocker.patch.object(
        worker_module, "find_descr_with_diagnostics", return_value=DescrDetection(True, frame, [0, 0, 10, 10])
    )
    confirm = mocker.patch.object(worker_module, "confirmation_crop", return_value=frame)
    locate = mocker.patch.object(worker_module, "locate_affix_markers", return_value=LocatorResult([], True))
    result = mocker.patch.object(worker_module, "Filter").return_value.should_keep
    result.return_value = FilterResult(True, [MatchedFilter("A")])
    worker = HighlightingWorker(overlay, CENTERS, CENTERS)
    for _ in range(2):
        worker.evaluate_item_and_queue_draw(item, Event())
    assert capture.call_count == 4
    assert confirm.call_count == 2
    assert result.call_count == 2
    assert detect.call_count == locate.call_count == 1
    result.return_value = FilterResult(True, [MatchedFilter("B")])
    worker.evaluate_item_and_queue_draw(item, Event())
    assert locate.call_count == 2
    frame[0, 0, 0] = 255
    worker.evaluate_item_and_queue_draw(item, Event())
    assert detect.call_count == 2
    assert locate.call_count == 3
    worker.stop()
    assert worker._last is None


def test_pointer_departure_clears_without_another_screen_read(mocker):
    center, adjacent, *_ = SlotGrid.STASH.centers()
    mocker.patch.object(worker_module, "monitor_to_window", side_effect=lambda p: p)
    position = mocker.patch.object(
        worker_module, "pointer_position", side_effect=[center, (center[0] + 3, center[1]), adjacent]
    )
    presence = mocker.Mock()
    presence.is_visible.return_value = False
    overlay = _RecordingOverlay(None, mocker)
    clear = mocker.spy(overlay, "clear")
    HighlightingWorker(overlay, CENTERS, CENTERS).check_for_item_still_selected(center, presence, Event())
    clear.assert_called_once()
    assert position.call_count == 3
    presence.is_visible.assert_not_called()


@pytest.mark.parametrize("cancelled", [False, True])
def test_stationary_pointer_still_checks_for_a_closed_menu_unless_cancelled(mocker, cancelled):
    center = SlotGrid.CHARACTER.centers()[0]
    mocker.patch.object(worker_module, "monitor_to_window", side_effect=lambda p: p)
    mocker.patch.object(worker_module, "pointer_position", return_value=center)
    mocker.patch.object(worker_module, "monotonic", side_effect=[0, 0, 0.16])
    cancel = Event()
    mocker.patch.object(worker_module, "sleep", side_effect=lambda _: cancel.set() if cancelled else None)
    presence = mocker.Mock()
    presence.is_visible.return_value = False
    overlay = _RecordingOverlay(None, mocker)
    clear = mocker.spy(overlay, "clear")
    HighlightingWorker(overlay, CENTERS, CENTERS).check_for_item_still_selected(center, presence, cancel)
    if cancelled:
        presence.is_visible.assert_not_called()
        clear.assert_not_called()
    else:
        presence.is_visible.assert_called_once_with(center)
        clear.assert_called_once()


def test_vendor_row_outside_icon_keeps_highlight_while_tooltip_is_visible(mocker):
    center = SlotGrid.VENDOR.centers()[0]
    mocker.patch.object(worker_module, "monitor_to_window", side_effect=lambda p: p)
    mocker.patch.object(worker_module, "pointer_position", return_value=(center[0] - 100, center[1]))
    cancel = Event()
    presence = mocker.Mock()
    presence.is_visible.side_effect = lambda _: cancel.set() or True
    overlay = _RecordingOverlay(None, mocker)
    clear = mocker.spy(overlay, "clear")
    HighlightingWorker(overlay, CENTERS, CENTERS).check_for_item_still_selected(center, presence, cancel)
    clear.assert_not_called()
    presence.is_visible.assert_called_once_with(center)
