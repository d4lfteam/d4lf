import logging
import threading
from threading import Event, Thread
from typing import TYPE_CHECKING

import numpy as np

import src.perception
from src.automation import pointer_position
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
    crop,
    find_descr,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    locate_affix_markers,
    monitor_to_window,
    screenshot,
)

if TYPE_CHECKING:
    from src.item import Item
    from src.loot.highlighting.overlay import HighlightingVisionMode
    from src.loot.highlighting.pipeline import ItemRoi, Point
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
    def __init__(self, frame: np.ndarray, detection: DescrDetection) -> None:
        self.regions: list[tuple[tuple[int, int, int, int], np.ndarray]] = []
        self._remember(frame, detection)

    def _remember(self, frame: np.ndarray, detection: DescrDetection) -> None:
        self.shape = frame.shape
        self.regions.clear()
        if detection.top_left_match is not None and detection.separator_match is not None:
            for match in (detection.top_left_match, detection.separator_match):
                x, y, width, height = match.region
                region = (x, y, width, height)
                self.regions.append((region, crop(frame, region).copy()))

    def is_visible(self, frame: np.ndarray, item_center: Point) -> bool:
        # Unchanged border and separator pixels still provide the evidence that established visibility.
        if (
            frame.shape == self.shape
            and bool(self.regions)
            and all(np.array_equal(crop(frame, region), pixels) for region, pixels in self.regions)
        ):
            return True
        detection = find_descr_with_diagnostics(frame, item_center)
        if detection.found:
            self._remember(frame, detection)
        return detection.found


class HighlightingWorker:
    def __init__(
        self, overlay: HighlightingVisionMode, possible_centers: np.ndarray, possible_vendor_centers: np.ndarray
    ) -> None:
        self._overlay = overlay
        self._possible_centers = possible_centers
        self._possible_vendor_centers = possible_vendor_centers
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

    def on_tts(self, _: list[str]) -> None:
        try:
            item_descr = src.perception.read_latest_item()
        except Exception:
            screenshot("tts_error", img=capture())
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
                item_center = select_target_center(
                    monitor_to_window(pointer_position()),
                    self._possible_centers,
                    self._possible_vendor_centers,
                    is_in_shop=item_descr.is_in_shop,
                )

                check_for_thread_cancellation(cancel_event)
                while not clear_done.wait(0.10):
                    check_for_thread_cancellation(cancel_event)
                frame = capture()
                detection = find_descr_with_diagnostics(frame, item_center)
                if detection.cropped_descr is None or detection.crop_roi is None:
                    clear_done = self._overlay.clear()
                    check_for_thread_cancellation(cancel_event)
                    cancel_event.wait(0.15)
                    continue

                cancel_event.wait(_FRAME_RETRY_DELAY_SECONDS)
                check_for_thread_cancellation(cancel_event)
                _, cropped_descr_check, _ = find_descr(capture(force_new=True), item_center)
                if (
                    cropped_descr_check is not None
                    and compare_histograms(detection.cropped_descr, cropped_descr_check) >= _MIN_STABLE_HISTOGRAM_SCORE
                ):
                    self._render_confirmed_item(
                        item_descr,
                        item_center,
                        detection,
                        detection.cropped_descr,
                        as_item_roi(detection.crop_roi),
                        _TooltipPresence(frame, detection),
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
        ignored_item = is_ignored_item(item_descr)
        if ignored_item:
            self._overlay.submit(RenderCommand(item_descr, item_roi))

        check_for_thread_cancellation(cancel_event)
        if not self.clear_when_item_not_selected_thread:
            clear_cancel_event = threading.Event()
            self.clear_when_item_not_selected_thread_cancel_event = clear_cancel_event
            self.clear_when_item_not_selected_thread = threading.Thread(
                target=self.check_for_item_still_selected, args=(item_center, presence, clear_cancel_event), daemon=True
            )
            self.clear_when_item_not_selected_thread.start()

        if ignored_item or item_descr != self._overlay.current_item:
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

            locator_result = locate(detection, tooltip_image)
            if not locator_result.reliable:
                # Bullet templates may still be fading after the tooltip is confirmed.
                cancel_event.wait(_FRAME_RETRY_DELAY_SECONDS)
                check_for_thread_cancellation(cancel_event)
                retry_detection = find_descr_with_diagnostics(capture(), item_center)
                if retry_detection.cropped_descr is not None and retry_detection.crop_roi is not None:
                    locator_result = locate(retry_detection, retry_detection.cropped_descr)
                    item_roi = as_item_roi(retry_detection.crop_roi)

        self._overlay.submit(RenderCommand(item_descr, item_roi, evaluation, locator_result))

    def check_for_item_still_selected(
        self, item_center: Point, presence: _TooltipPresence, cancel_event: Event
    ) -> None:
        while not cancel_event.is_set():
            if not presence.is_visible(capture(), item_center):
                self._overlay.clear()
                break
            if cancel_event.wait(0.15):
                break
        self.clear_when_item_not_selected_thread = None
