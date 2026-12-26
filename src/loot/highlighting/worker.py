import logging
import threading
from threading import Event, Thread
from time import monotonic, sleep
from typing import TYPE_CHECKING

import cv2
import numpy as np

import src.perception
from src.automation import SlotGrid, pointer_position
from src.game_data import is_sigil
from src.item.filter import Filter
from src.loot.colors import is_ignored_item
from src.loot.highlighting.pipeline import (
    FilterOutcome,
    RenderCommand,
    as_item_roi,
    classify_filter_outcome,
    select_target_center,
)
from src.perception import (
    capture,
    compare_histograms,
    confirmation_crop,
    crop,
    find_descr_with_diagnostics,
    get_center,
    get_separator_match_in_crop,
    locate_affix_markers,
    monitor_to_window,
    save_diagnostic,
    tooltip_region,
)
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    from src.item import Item
    from src.loot.highlighting.overlay import HighlightingVisionMode
    from src.loot.highlighting.pipeline import FilterEvaluation, ItemRoi, Point
    from src.perception import DescrDetection, LocatorResult

LOGGER = logging.getLogger(__name__)
_FRAME_RETRY_DELAY_SECONDS = 0.01
_MAX_CONFIRMATION_ATTEMPTS = 5
_MIN_STABLE_HISTOGRAM_SCORE = 0.99


class CancellationRequestedError(Exception):
    pass


def check_for_thread_cancellation(cancel_event: Event) -> None:
    if cancel_event.is_set():
        raise CancellationRequestedError


def stop_thread_and_wait(thread: Thread | None, cancel_event: Event | None) -> None:
    if thread is None or cancel_event is None:
        return
    cancel_event.set()
    thread.join()


class _TooltipPresence:
    def __init__(self, frame: np.ndarray, detection: DescrDetection, strip: ItemRoi) -> None:
        self.strip = strip
        self.regions: list[tuple[ItemRoi, np.ndarray]] = []
        self._remember(frame, detection)

    def _remember(self, frame: np.ndarray, detection: DescrDetection) -> None:
        self.regions.clear()
        if detection.top_left_match is None or detection.separator_match is None:
            return
        border = detection.top_left_match.region
        line = detection.separator_match.region
        left = min(border[0], line[0])
        top = min(border[1], line[1])
        right = max(border[0] + border[2], line[0] + line[2])
        bottom = max(border[1] + border[3], line[1] + line[3])
        self.patch = (self.strip[0] + left, top, right - left, bottom - top)
        for region in (border, line):
            x, y, w, h = region
            self.regions.append(((x - left, y - top, w, h), crop(frame, region).copy()))

    def is_visible(self, item_center: Point) -> bool:
        if self.strip != tooltip_region(item_center):
            return False
        if self.regions:
            patch = capture(region=self.patch)
            if all(np.array_equal(crop(patch, region), pixels) for region, pixels in self.regions):
                return True
        frame = capture(region=self.strip, force_new=True)
        detection = find_descr_with_diagnostics(frame, item_center, self.strip[0])
        if detection.found:
            self._remember(frame, detection)
        return detection.found


class _LastTooltip:
    def __init__(self, frame: np.ndarray, center: Point, strip: ItemRoi, detection: DescrDetection) -> None:
        self.frame = frame
        self.center = center
        self.strip = strip
        self.templates = get_ui_coordinates().templates
        self.detection = detection
        self.markers: tuple[Item, FilterEvaluation, LocatorResult] | None = None

    def matches(self, frame: np.ndarray, center: Point, strip: ItemRoi) -> bool:
        return (
            self.center == center
            and self.strip == strip
            and self.templates is get_ui_coordinates().templates
            and frame.shape == self.frame.shape
            and cv2.norm(frame, self.frame, cv2.NORM_INF) == 0
        )


def slot_centers() -> tuple[np.ndarray, np.ndarray]:
    common = SlotGrid.CHARACTER.centers() + get_ui_coordinates().pos.possible_centers
    return np.array(common + SlotGrid.STASH.centers()), np.array(common + SlotGrid.VENDOR.centers())


class HighlightingWorker:
    def __init__(
        self, overlay: HighlightingVisionMode, possible_centers: np.ndarray, possible_vendor_centers: np.ndarray
    ) -> None:
        self._last: _LastTooltip | None = None
        self._overlay = overlay
        self._resolution = get_ui_coordinates().resolution
        self._possible_centers, self._possible_vendor_centers = possible_centers, possible_vendor_centers
        self.evaluate_item_thread: Thread | None = None
        self.evaluate_item_thread_cancel_event: Event | None = None
        self.clear_when_item_not_selected_thread: Thread | None = None
        self.clear_when_item_not_selected_thread_cancel_event: Event | None = None

    def stop(self) -> None:
        stop_thread_and_wait(self.evaluate_item_thread, self.evaluate_item_thread_cancel_event)
        self.evaluate_item_thread = None
        stop_thread_and_wait(
            self.clear_when_item_not_selected_thread, self.clear_when_item_not_selected_thread_cancel_event
        )
        self.clear_when_item_not_selected_thread = None
        self._last = None

    def on_tts(self, _: list[str]) -> None:
        try:
            item_descr = src.perception.read_latest_item()
        except Exception:
            save_diagnostic("tts_error", img=capture())
            LOGGER.exception(f"Error in TTS read_descr. {src.perception.latest_item_lines()=}")
            return
        LOGGER.debug(f"Parsed item based on TTS: {item_descr}")

        if item_descr is None:
            # A transient second TTS event can be unparseable while the same tooltip remains visible.
            return

        self._overlay.current_item = item_descr

        stop_thread_and_wait(self.evaluate_item_thread, self.evaluate_item_thread_cancel_event)

        cancel_event = threading.Event()
        self.evaluate_item_thread_cancel_event = cancel_event
        self.evaluate_item_thread = threading.Thread(
            target=self.evaluate_item_and_queue_draw, args=(item_descr, cancel_event), daemon=True
        )
        self.evaluate_item_thread.start()

    def evaluate_item_and_queue_draw(self, item_descr: Item, cancel_event: Event) -> None:
        # The FIFO queue may contain draws from the previous worker, so clear after those draws run.
        clear_done = self._overlay.clear()
        stop_thread_and_wait(
            self.clear_when_item_not_selected_thread, self.clear_when_item_not_selected_thread_cancel_event
        )
        self.clear_when_item_not_selected_thread = None

        # Wait for two matching captures to avoid reading the tooltip during its fade-in.
        try:
            for _ in range(_MAX_CONFIRMATION_ATTEMPTS):
                check_for_thread_cancellation(cancel_event)
                if self._resolution != get_ui_coordinates().resolution:
                    self._possible_centers, self._possible_vendor_centers = slot_centers()
                    self._resolution = get_ui_coordinates().resolution
                item_center = select_target_center(
                    monitor_to_window(pointer_position()),
                    self._possible_centers,
                    self._possible_vendor_centers,
                    is_in_shop=item_descr.is_in_shop,
                )

                check_for_thread_cancellation(cancel_event)
                while not clear_done.wait(0.10):
                    check_for_thread_cancellation(cancel_event)
                strip = tooltip_region(item_center)
                frame = capture(region=strip)
                previous = self._last
                if previous is not None and previous.matches(frame, item_center, strip):
                    detection = previous.detection
                else:
                    # A view into a cached full-screen capture would keep the entire frame alive.
                    if isinstance(frame.base, np.ndarray):
                        frame = np.ascontiguousarray(frame)
                    detection = find_descr_with_diagnostics(frame, item_center, strip[0])
                    previous = None
                if detection.cropped_descr is None or detection.crop_roi is None:
                    clear_done = self._overlay.clear()
                    check_for_thread_cancellation(cancel_event)
                    cancel_event.wait(0.15)
                    continue

                cancel_event.wait(_FRAME_RETRY_DELAY_SECONDS)
                check_for_thread_cancellation(cancel_event)
                if strip != tooltip_region(item_center):
                    continue
                second = capture(force_new=True, region=strip)
                cropped_descr_check = confirmation_crop(frame, second, item_center, detection, strip[0])
                if (
                    cropped_descr_check is not None
                    and compare_histograms(detection.cropped_descr, cropped_descr_check) >= _MIN_STABLE_HISTOGRAM_SCORE
                ):
                    self._last = previous or _LastTooltip(frame, item_center, strip, detection)
                    self._render_confirmed_item(
                        item_descr,
                        item_center,
                        detection,
                        detection.cropped_descr,
                        as_item_roi(detection.crop_roi, strip[0]),
                        _TooltipPresence(frame, detection, strip),
                        cancel_event,
                    )
                    return
        except CancellationRequestedError:
            pass
        except Exception:
            LOGGER.exception(
                "Error in vision mode. If an item was mid-transition this is harmless; if it repeats, please create a bug report."
            )
        finally:
            self.evaluate_item_thread = None

    def _render_confirmed_item(
        self,
        item_descr: Item,
        item_center: Point,
        detection: DescrDetection,
        tooltip_image: np.ndarray,
        item_roi: ItemRoi,
        presence: _TooltipPresence,
        cancel_event: Event,
    ) -> None:
        check_for_thread_cancellation(cancel_event)
        if is_ignored_item(item_descr):
            self._overlay.submit(RenderCommand(item_descr, item_roi))
            self._watch_tooltip(item_center, presence)
            return

        check_for_thread_cancellation(cancel_event)
        if item_descr != self._overlay.current_item:
            return
        evaluation = classify_filter_outcome(Filter().should_keep(item_descr))
        if evaluation.outcome is FilterOutcome.SKIPPED:
            return

        locator_result = None
        if evaluation.outcome is FilterOutcome.MATCH and not is_sigil(item_descr.item_type):

            def locate(detection: DescrDetection, tooltip_image: np.ndarray) -> LocatorResult:
                return locate_affix_markers(
                    tooltip_image=tooltip_image,
                    item=item_descr,
                    matched_affixes=list(evaluation.matched_affixes),
                    aspect_matched=evaluation.aspect_matched,
                    short_separator_match=get_separator_match_in_crop(detection),
                )

            last = self._last
            if last is not None and last.markers is not None and last.markers[:2] == (item_descr, evaluation):
                locator_result = last.markers[2]
            else:
                locator_result = locate(detection, tooltip_image)
                if last is not None and locator_result.reliable:
                    last.markers = (item_descr, evaluation, locator_result)
            if not locator_result.reliable:
                # Bullet templates may still be fading after the tooltip is confirmed.
                cancel_event.wait(_FRAME_RETRY_DELAY_SECONDS)
                check_for_thread_cancellation(cancel_event)
                retry_detection = find_descr_with_diagnostics(
                    capture(region=presence.strip), item_center, presence.strip[0]
                )
                if retry_detection.cropped_descr is not None and retry_detection.crop_roi is not None:
                    locator_result = locate(retry_detection, retry_detection.cropped_descr)
                    item_roi = as_item_roi(retry_detection.crop_roi, presence.strip[0])

        self._overlay.submit(RenderCommand(item_descr, item_roi, evaluation, locator_result))
        self._watch_tooltip(item_center, presence)

    def _watch_tooltip(self, item_center: Point, presence: _TooltipPresence) -> None:
        # Queue the draw first so an immediate pointer exit cannot leave a stale highlight.
        cancel = Event()
        self.clear_when_item_not_selected_thread_cancel_event = cancel
        self.clear_when_item_not_selected_thread = threading.Thread(
            target=self.check_for_item_still_selected, args=(item_center, presence, cancel), daemon=True
        )
        self.clear_when_item_not_selected_thread.start()

    def check_for_item_still_selected(
        self, item_center: Point, presence: _TooltipPresence, cancel_event: Event
    ) -> None:
        slot = next((rect for grid in SlotGrid for rect in grid.rectangles() if get_center(rect) == item_center), None)
        while not cancel_event.is_set():
            if slot is None:
                if cancel_event.wait(0.15):
                    break
            elif _left_slot(slot, cancel_event):
                self._overlay.clear()
                break
            if not cancel_event.is_set() and not presence.is_visible(item_center):
                self._overlay.clear()
                break
        self.clear_when_item_not_selected_thread = None


def _left_slot(slot: ItemRoi, cancel: Event) -> bool:
    x, y, width, height = slot
    deadline = monotonic() + 0.15
    while not cancel.is_set() and monotonic() < deadline:
        px, py = monitor_to_window(pointer_position())
        if not (x <= px < x + width and y <= py < y + height):
            return True
        sleep(0.006)
    return False
