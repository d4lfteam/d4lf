import time
import typing
from threading import Event, Thread
from typing import override

import numpy as np
import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture, MockType

import src.loot.highlighting.worker as worker_module
from src.automation import SlotGrid
from src.game_data import ItemType
from src.item import Affix, FilterResult, Item, MatchedFilter
from src.loot.highlighting import repeats
from src.loot.highlighting.overlay import ClearCommand, HighlightingVisionMode, OverlayCommand
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.loot.highlighting.worker import CancellationRequestedError
from src.perception import DescrDetection, Feature, LocatedMarker, LocatorResult
from src.settings import coordinates, get_ui_coordinates


class _RecordingOverlay(HighlightingVisionMode):
    def __init__(self, item: Item | None, mocker: MockerFixture) -> None:
        super().__init__(mocker.Mock(), mocker.Mock())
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


@pytest.fixture
def overlay(mocker: MockerFixture) -> _RecordingOverlay:
    return _RecordingOverlay(Item(name="helm", item_type=ItemType.Helm), mocker)


@pytest.fixture
def pointer(mocker: MockerFixture) -> MockType:
    mocker.patch.object(worker_module, "monitor_to_window", side_effect=lambda position: position)
    return mocker.patch.object(worker_module, "pointer_position", return_value=(0, 0))


@pytest.fixture
def cleared(overlay, mocker: MockerFixture) -> None:
    done = Event()
    done.set()
    mocker.patch.object(overlay, "clear", return_value=done)


def _patch(mocker: MockerFixture, name: str, **kwargs) -> MockType:
    return mocker.patch.object(worker_module, name, **kwargs)


def test_repeated_tts_reuses_parse_until_stop(overlay, mocker: MockerFixture) -> None:
    worker = overlay.worker
    parse = mocker.patch.object(repeats, "parse_item_text", side_effect=[Item(), Item()])
    evaluate = mocker.patch.object(worker, "evaluate_item_and_queue_draw")

    worker.on_tts(["helm"])
    worker.on_tts(["helm"])
    worker.stop()

    parse.assert_called_once_with(["helm"])
    assert evaluate.call_count == 2

    worker.on_tts(["helm"])
    worker.stop()

    assert parse.call_count == 2
    assert evaluate.call_count == 3


def test_unparsed_tts_keeps_existing_item_overlay(overlay, mocker: MockerFixture) -> None:
    item = overlay.current_item
    mocker.patch.object(repeats, "parse_item_text", return_value=None)

    overlay.worker.on_tts([])
    overlay.drain()

    assert overlay.current_item is item
    assert overlay.drawn == []


@pytest.mark.parametrize(
    ("item_type", "result", "outcome"),
    [
        (ItemType.Sigil, FilterResult(skipped=True), []),
        (ItemType.Sigil, FilterResult(True, [MatchedFilter("Mythic Sigil")]), [FilterOutcome.MATCH]),
        (ItemType.Helm, FilterResult(False), [FilterOutcome.NO_MATCH]),
        (ItemType.Gem, None, [None]),
    ],
)
@pytest.mark.usefixtures("pointer", "cleared")
def test_only_unskipped_items_are_drawn(overlay, mocker: MockerFixture, item_type, result, outcome) -> None:
    item = overlay.current_item = Item(name="item", item_type=item_type)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    _patch(mocker, "capture", return_value=frame)
    _patch(mocker, "find_descr_with_diagnostics", return_value=DescrDetection(True, frame, [0, 0, 10, 10]))
    _patch(mocker, "confirmation_crop", return_value=frame)
    _patch(mocker, "Filter").return_value.should_keep.return_value = result
    _patch(mocker, "Thread")

    overlay.worker.evaluate_item_and_queue_draw(item, Event())
    overlay.drain()

    assert [command.evaluation and command.evaluation.outcome for command in overlay.drawn] == outcome


@pytest.fixture
def drawn_at_detection(overlay, pointer, mocker: MockerFixture) -> list[list[str]]:
    drawn: list[list[str]] = []
    _patch(mocker, "capture", return_value=np.zeros((10, 10, 4), np.uint8))

    def detect(*_args, **_kwargs):
        drawn.append([type(command).__name__ for command in overlay.drawn])
        raise CancellationRequestedError

    _patch(mocker, "find_descr_with_diagnostics", side_effect=detect)
    return drawn


def test_detection_waits_for_own_clear_behind_pending_match_draw(overlay, drawn_at_detection) -> None:
    item = overlay.current_item
    overlay.submit(RenderCommand(item, (0, 0, 10, 10), FilterEvaluation(FilterOutcome.MATCH, FilterResult(True))))

    thread = Thread(target=overlay.worker.evaluate_item_and_queue_draw, args=(item, Event()), daemon=True)
    thread.start()
    overlay.drain_later(0.2)
    thread.join(timeout=2)

    assert not thread.is_alive()
    assert drawn_at_detection == [["RenderCommand", "ClearCommand"]]


def test_cancellation_ends_thread_waiting_for_clear(overlay, drawn_at_detection, mocker: MockerFixture) -> None:
    mocker.patch.object(repeats, "parse_item_text", return_value=overlay.current_item)
    worker = overlay.worker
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


def test_visibility_poll_reuses_unchanged_regions_and_clears_after_redetection(overlay, mocker: MockerFixture) -> None:
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    detection = DescrDetection(
        found=True,
        top_left_match=Feature(center=(5, 5), name="border", region=[0, 0, 10, 10]),
        separator_match=Feature(center=(10, 20), name="separator", region=[0, 18, 20, 4]),
    )
    strip = (320, 0, 100, 100)
    _patch(mocker, "tooltip_region", return_value=strip)
    presence = worker_module._TooltipPresence(frame, detection, strip)
    assert all(not np.shares_memory(frame, pixels) for _, pixels in presence.regions)
    changed_background = frame.copy()
    changed_background[90, 90] = 255
    moved_tooltip = frame.copy()
    moved_tooltip[5, 5] = 255
    gone = moved_tooltip.copy()
    gone[20, 10] = 255
    capture = _patch(
        mocker,
        "capture",
        side_effect=[frame, changed_background, moved_tooltip, moved_tooltip, moved_tooltip, gone, gone],
    )
    detect = _patch(mocker, "find_descr_with_diagnostics", side_effect=[detection, DescrDetection(found=False)])
    clear = mocker.spy(overlay, "clear")
    cancel = Event()
    mocker.patch.object(cancel, "wait", return_value=False)
    anchor = (10, 10)

    overlay.worker.check_for_item_still_selected(anchor, presence, cancel)

    assert capture.call_count == 7
    assert capture.call_args_list[0].kwargs["region"] == (320, 0, 20, 22)
    assert capture.call_args_list[-1].kwargs["region"] == strip
    first, second = detect.call_args_list
    assert first.args[0] is moved_tooltip
    assert second.args[0] is gone
    assert first.args[1] == second.args[1] == anchor
    clear.assert_called_once()


@pytest.mark.usefixtures("pointer", "cleared")
def test_missing_tooltip_retry_waits_on_cancellation(overlay, mocker: MockerFixture) -> None:
    _patch(mocker, "capture")
    detect = _patch(mocker, "find_descr_with_diagnostics", return_value=DescrDetection(found=False))
    cancel = Event()
    wait = mocker.patch.object(cancel, "wait", side_effect=lambda _: cancel.set())

    overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, cancel)

    wait.assert_called_once()
    detect.assert_called_once()


@pytest.mark.usefixtures("pointer", "cleared")
def test_repeat_tooltip_verifies_fresh_frame_and_rechecks_changed_matches(overlay, mocker: MockerFixture) -> None:
    _patch(mocker, "Thread")
    frame = np.zeros((10, 10, 4), np.uint8)
    capture = _patch(mocker, "capture", side_effect=lambda **_: frame.copy())
    detect = _patch(mocker, "find_descr_with_diagnostics", return_value=DescrDetection(True, frame, [0, 0, 10, 10]))
    confirm = _patch(mocker, "confirmation_crop", return_value=frame)
    locate = _patch(mocker, "locate_affix_markers", return_value=LocatorResult([], True))
    result = _patch(mocker, "Filter").return_value.should_keep
    for profile in ("A", "A", "B"):
        result.return_value = FilterResult(True, [MatchedFilter(profile)])
        overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, Event())
    assert capture.call_count == 6
    assert confirm.call_count == result.call_count == detect.call_count == locate.call_count == 3
    overlay.worker.stop()


@pytest.mark.usefixtures("pointer", "cleared")
def test_unreliable_markers_are_located_again_in_a_new_frame(overlay, mocker: MockerFixture) -> None:
    affix = Affix(name="armor")
    first, second = np.zeros((10, 10, 4), np.uint8), np.ones((8, 8, 4), np.uint8)
    _patch(mocker, "Thread")
    _patch(mocker, "tooltip_region", return_value=(100, 0, 50, 50))
    _patch(mocker, "capture", return_value=first)
    _patch(
        mocker,
        "find_descr_with_diagnostics",
        side_effect=[DescrDetection(True, first, [1, 2, 10, 10]), DescrDetection(True, second, [3, 4, 8, 8])],
    )
    _patch(mocker, "confirmation_crop", return_value=first)
    located = LocatorResult([LocatedMarker("affix", 0, (1, 1))], reliable=True)
    locate = _patch(mocker, "locate_affix_markers", side_effect=[LocatorResult([], reliable=False), located])
    match = MatchedFilter("A", [affix], aspect_match=True)
    _patch(mocker, "Filter").return_value.should_keep.return_value = FilterResult(True, [match])

    overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, Event())
    overlay.drain()

    initial, retried = locate.call_args_list
    assert initial.kwargs["tooltip_image"] is first
    assert retried.kwargs["tooltip_image"] is second
    assert locate.call_args.kwargs["matched_affixes"] == [affix]
    assert locate.call_args.kwargs["aspect_matched"]
    (command,) = overlay.drawn
    assert command.item_roi == (103, 4, 8, 8)
    assert command.locator_result is located


@pytest.fixture
def presence(mocker: MockerFixture):
    presence = mocker.Mock()
    presence.is_visible.return_value = False
    return presence


def test_pointer_departure_clears_without_another_screen_read(overlay, pointer, presence, mocker):
    center, adjacent, *_ = SlotGrid.STASH.centers()
    pointer.side_effect = [center, (center[0] + 3, center[1]), adjacent]
    clear = mocker.spy(overlay, "clear")
    overlay.worker.check_for_item_still_selected(center, presence, Event())
    clear.assert_called_once()
    assert pointer.call_count == 3
    presence.is_visible.assert_not_called()


@pytest.mark.parametrize("cancelled", [False, True])
def test_stationary_pointer_still_checks_for_a_closed_menu_unless_cancelled(
    overlay, pointer, presence, mocker, cancelled
):
    center = pointer.return_value = SlotGrid.CHARACTER.centers()[0]
    _patch(mocker, "monotonic", side_effect=[0, 0, 0.16])
    cancel = Event()
    _patch(mocker, "sleep", side_effect=lambda _: cancel.set() if cancelled else None)
    clear = mocker.spy(overlay, "clear")
    overlay.worker.check_for_item_still_selected(center, presence, cancel)
    assert presence.is_visible.call_args_list == ([] if cancelled else [mocker.call(center)])
    assert clear.call_count == int(not cancelled)


def test_vendor_hover_uses_tooltip_visibility_across_the_whole_row(overlay, pointer, presence, mocker):
    center = SlotGrid.VENDOR.centers()[0]
    pointer.return_value = (center[0] // 2, center[1])
    presence.is_visible.side_effect = [True, False]
    clear = mocker.spy(overlay, "clear")
    cancel = Event()
    mocker.patch.object(cancel, "wait", return_value=False)
    overlay.worker.check_for_item_still_selected(center, presence, cancel)
    assert presence.is_visible.call_count == 2
    clear.assert_called_once()


@pytest.mark.usefixtures("pointer", "cleared")
@pytest.mark.parametrize(("found", "captures"), [(False, 2), (True, 3)])
def test_tooltip_polling_stops_at_deadline(overlay, mocker, found, captures):
    frame = np.zeros((10, 10, 4), np.uint8)
    clock = _patch(mocker, "monotonic", return_value=0.0)
    cancel = Event()

    def advance(_delay: float) -> None:
        clock.return_value += 0.6

    mocker.patch.object(cancel, "wait", side_effect=advance)
    capture = _patch(mocker, "capture", side_effect=[frame] * captures + [pytest.fail.Exception("late capture")])
    detection = DescrDetection(True, frame, [0, 0, 10, 10]) if found else DescrDetection(False)
    detect = _patch(mocker, "find_descr_with_diagnostics", return_value=detection)
    confirm = _patch(mocker, "confirmation_crop", return_value=None)
    render = mocker.patch.object(overlay.worker, "_render_confirmed_item")

    overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, cancel)

    assert detect.call_count == 2
    assert confirm.call_count == int(found)
    assert capture.call_count == captures
    render.assert_not_called()


@pytest.mark.usefixtures("pointer", "cleared")
def test_confirmation_finishing_after_deadline_does_not_draw(overlay, mocker):
    frame = np.zeros((10, 10, 4), np.uint8)
    clock = _patch(mocker, "monotonic", return_value=0.0)

    def confirm(*_args):
        clock.return_value = 1.1
        return frame

    capture = _patch(mocker, "capture", side_effect=[frame, frame])
    _patch(mocker, "find_descr_with_diagnostics", return_value=DescrDetection(True, frame, [0, 0, 10, 10]))
    _patch(mocker, "confirmation_crop", side_effect=confirm)
    render = mocker.patch.object(overlay.worker, "_render_confirmed_item")

    overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, Event())

    assert capture.call_count == 2
    render.assert_not_called()


@pytest.mark.usefixtures("cleared")
def test_hover_after_resize_uses_new_centers(overlay, pointer, mocker, monkeypatch):
    ui = get_ui_coordinates()
    original = ui.resolution
    pointer.return_value = (1497, 122)
    strip = _patch(mocker, "tooltip_region", side_effect=CancellationRequestedError)

    def hover_during_resize(centers):
        overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, Event())
        yield from centers

    try:
        ui.set_resolution((3840, 2160))
        with monkeypatch.context() as patch:
            patch.setattr(coordinates, "ITEM_CENTERS", hover_during_resize(coordinates.ITEM_CENTERS))
            ui.set_resolution((1920, 1080))
        overlay.worker.evaluate_item_and_queue_draw(overlay.current_item, Event())
        assert strip.call_count == 2
        assert strip.call_args == mocker.call((1497, 122))
    finally:
        ui.set_resolution(original)
