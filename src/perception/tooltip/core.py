from dataclasses import dataclass

import numpy as np

from src.perception.image import crop
from src.perception.matching.config import SearchConfig
from src.perception.matching.engine import search
from src.perception.matching.models import SearchResult, TemplateMatch
from src.perception.roi import fit_roi_to_window_size, intersect
from src.perception.tooltip.edges import find_edge
from src.perception.tooltip.texture import find_seperator_short
from src.settings import get_ui_coordinates

ITEM_TOP_LEFT_THRESHOLD = 0.80
ITEM_BOTTOM_EDGE_THRESHOLD = 0.54

ITEM_TOP_LEFT_TEMPLATES = (
    "item_top_left_common",
    "item_top_left_legendary",
    "item_top_left_magic",
    "item_top_left_magic_1080p_special",
    "item_top_left_mythic",
    "item_top_left_mythic_unique_1",
    "item_top_left_mythic_unique_2",
    "item_top_left_mythic_unique_3",
    "item_top_left_mythic_unique_4",
    "item_top_left_rare",
    "item_top_left_set",
    "item_top_left_unique",
)


@dataclass(frozen=True)
class DescrDetection:
    found: bool
    cropped_descr: np.ndarray | None = None
    crop_roi: list[int] | None = None
    top_left_match: TemplateMatch | None = None
    separator_match: TemplateMatch | None = None
    bottom_match: TemplateMatch | None = None
    failure_reason: str | None = None


def _choose_best_match(result: SearchResult, anchor_x: int) -> TemplateMatch | None:
    if not result.matches:
        return None
    return min(result.matches, key=lambda candidate: (abs(candidate.center[0] - anchor_x), -candidate.score))


def tooltip_region(anchor: tuple[int, int]) -> tuple[int, int, int, int]:
    ui = get_ui_coordinates()
    width, height = ui.pos.window_dimensions
    search_roi = ui.roi.rel_descr_search_right if anchor[0] < width / 2 else ui.roi.rel_descr_search_left
    margin = int(ui.offsets.item_descr_width * 0.03)
    start = anchor[0] + int(search_roi[0])
    left = max(0, start - margin)
    right = min(width, start + int(search_roi[2]) + ui.offsets.item_descr_width + margin)
    return left, 0, right - left, height


def confirmation_crop(
    frame: np.ndarray, second: np.ndarray, anchor: tuple[int, int], detection: DescrDetection, left: int = 0
) -> np.ndarray | None:
    markers = (detection.top_left_match, detection.separator_match, detection.bottom_match)
    if (
        frame.shape == second.shape
        and detection.crop_roi is not None
        and all(
            marker is not None and np.array_equal(crop(frame, marker.region), crop(second, marker.region))
            for marker in markers
        )
    ):
        return crop(second, detection.crop_roi)
    return _find_descr_core(second, anchor, collect_diagnostics=False, left=left).cropped_descr


def _template_search(img: np.ndarray, anchor: int, roi: np.ndarray) -> SearchResult:
    search_roi = fit_roi_to_window_size(
        (roi[0] + anchor, roi[1], roi[2], roi[3]), get_ui_coordinates().pos.window_dimensions
    )
    if search_roi is None:
        return SearchResult()
    height = get_ui_coordinates().pos.window_dimensions[1]
    scale = height / 2160
    for box in (
        (search_roi[0] + int(30 * scale), int(140 * scale), int(90 * scale), int(90 * scale)),
        (search_roi[0], int(100 * scale), search_roi[2], int(400 * scale)),
    ):
        band = intersect(search_roi, box)
        if band:
            result = search(
                list(ITEM_TOP_LEFT_TEMPLATES),
                img,
                SearchConfig(threshold=ITEM_TOP_LEFT_THRESHOLD, roi=band, mode="all"),
            )
            if result.success:
                return result
    return search(
        ref=list(ITEM_TOP_LEFT_TEMPLATES),
        inp_img=img,
        config=SearchConfig(threshold=ITEM_TOP_LEFT_THRESHOLD, roi=search_roi, mode="all"),
    )


def find_descr(img: np.ndarray, anchor: tuple[int, int]) -> tuple[bool, np.ndarray | None, list[int] | None]:
    detection = _find_descr_core(img, anchor, collect_diagnostics=False)
    return detection.found, detection.cropped_descr, detection.crop_roi


def find_descr_with_diagnostics(img: np.ndarray, anchor: tuple[int, int], left: int = 0) -> DescrDetection:
    return _find_descr_core(img, anchor, collect_diagnostics=True, left=left)


def get_separator_match_in_crop(detection: DescrDetection) -> TemplateMatch | None:
    match = detection.separator_match
    if match is None or detection.crop_roi is None:
        return None
    crop_x, crop_y, _, _ = detection.crop_roi
    region_x, region_y, region_width, region_height = match.region
    return TemplateMatch(
        center=(match.center[0] - crop_x, match.center[1] - crop_y),
        region=[region_x - crop_x, region_y - crop_y, region_width, region_height],
        name=match.name,
        score=match.score,
    )


def _find_descr_core(
    img: np.ndarray, anchor: tuple[int, int], *, collect_diagnostics: bool, left: int = 0
) -> DescrDetection:
    ui_coordinates = get_ui_coordinates()
    item_descr_width = ui_coordinates.offsets.item_descr_width
    item_descr_pad = ui_coordinates.offsets.item_descr_pad
    window_width, window_height = ui_coordinates.pos.window_dimensions

    if anchor[0] < window_width / 2:
        search_roi = ui_coordinates.roi.rel_descr_search_right
    else:
        search_roi = ui_coordinates.roi.rel_descr_search_left
    local_x = anchor[0] - left
    match = _choose_best_match(_template_search(img, local_x, search_roi), local_x)
    if match is not None:
        offset_top = int(window_height * 0.03)
        roi_y = match.region[1] + offset_top
        search_height = window_height - roi_y - offset_top
        delta_x = int(item_descr_width * 0.03)
        roi = [match.region[0] - delta_x, roi_y, item_descr_width + 2 * delta_x, search_height]

        header = intersect(
            roi,
            (
                roi[0],
                match.region[1] + window_height * 100 // 2160,
                window_height * 480 // 2160,
                window_height * 550 // 2160,
            ),
        )
        separator_match = find_seperator_short(img, roi=list(header), mode="first") if header else None
        if separator_match is None:
            separator_match = find_seperator_short(img, roi=roi, mode="first")

        if separator_match is not None:
            off_bottom_of_descr = ui_coordinates.offsets.item_descr_off_bottom_edge
            roi_height = window_height - (2 * off_bottom_of_descr) - match.region[1]
            bottom_match = None
            lower = intersect(roi, (roi[0], window_height * 1100 // 2160, roi[2], window_height * 750 // 2160))
            for area in (lower, roi):
                if area is None:
                    continue
                bottom_match = find_edge(img, ["item_bottom_edge"], area, ITEM_BOTTOM_EDGE_THRESHOLD, candidates=1)
                if bottom_match is not None:
                    roi_height = bottom_match.center[1] - off_bottom_of_descr - match.region[1]
                    break
            crop_roi = intersect(
                [
                    match.region[0] + item_descr_pad,
                    match.region[1] + item_descr_pad,
                    item_descr_width - 2 * item_descr_pad,
                    roi_height,
                ],
                (0, 0, img.shape[1], img.shape[0]),
            )
            if crop_roi is None:
                return DescrDetection(
                    found=False,
                    top_left_match=match if collect_diagnostics else None,
                    separator_match=separator_match if collect_diagnostics else None,
                    bottom_match=bottom_match if collect_diagnostics else None,
                    failure_reason="invalid_crop",
                )
            return DescrDetection(
                found=True,
                cropped_descr=crop(img, crop_roi),
                crop_roi=list(crop_roi),
                top_left_match=match if collect_diagnostics else None,
                separator_match=separator_match if collect_diagnostics else None,
                bottom_match=bottom_match if collect_diagnostics else None,
            )

        return DescrDetection(
            found=False, top_left_match=match if collect_diagnostics else None, failure_reason="missing_separator"
        )

    return DescrDetection(found=False, failure_reason="missing_top_left_border")
