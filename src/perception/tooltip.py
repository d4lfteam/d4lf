from dataclasses import dataclass
from math import log

import cv2
import numpy as np

from src.perception.image import crop, identical
from src.perception.matching import TemplateMatch
from src.perception.roi import get_center, intersect
from src.settings import get_ui_coordinates

MIN_DIVIDER_CONTRAST = 2
MIN_MEAN_DIVIDER_CONTRAST = 15
MIN_TOP_CONTRAST = 32
MIN_SIDE_CONTRAST = 18
MAX_BODY_MEAN = 21
MAX_BODY_PEAK = 35
MIN_FOOTER_MEAN = 46
MAX_FOOTER_PEAK = 100
# Every tooltip has the same divider color, so it reveals the display gamma.
DIVIDER_BRIGHTNESS = 88
MIN_CALIBRATION_STEP = 10


@dataclass(frozen=True)
class DescrDetection:
    found: bool
    cropped_descr: np.ndarray | None = None
    crop_roi: list[int] | None = None
    top_left_match: TemplateMatch | None = None
    separator_match: TemplateMatch | None = None
    bottom_match: TemplateMatch | None = None
    failure_reason: str | None = None


def _relative_search_roi(anchor: tuple[int, int]) -> tuple[int, int, int, int]:
    ui = get_ui_coordinates()
    on_left = anchor[0] < ui.pos.window_dimensions[0] / 2
    x, y, width, height = map(int, ui.roi.rel_descr_search_right if on_left else ui.roi.rel_descr_search_left)
    return x, y, width, height


def tooltip_region(anchor: tuple[int, int]) -> tuple[int, int, int, int]:
    ui = get_ui_coordinates()
    width, height = ui.pos.window_dimensions
    x, _, search_width, _ = _relative_search_roi(anchor)
    margin = int(ui.offsets.item_descr_width * 0.03)
    start = anchor[0] + x
    left = max(0, start - margin)
    right = min(width, start + search_width + ui.offsets.item_descr_width + margin)
    return left, 0, right - left, height


def confirmation_crop(
    frame: np.ndarray, second: np.ndarray, anchor: tuple[int, int], detection: DescrDetection, left: int = 0
) -> np.ndarray | None:
    markers = (detection.top_left_match, detection.separator_match, detection.bottom_match)
    if (
        frame.shape == second.shape
        and detection.crop_roi is not None
        and all(
            marker is not None and identical(crop(frame, marker.region), crop(second, marker.region))
            for marker in markers
        )
    ):
        return crop(second, detection.crop_roi)
    return find_descr_with_diagnostics(second, anchor, left=left).cropped_descr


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


def _feature(name: str, x: int, y: int, width: int, height: int) -> TemplateMatch:
    region = (x, y, width, height)
    return TemplateMatch(get_center(region), name, list(region))


def _row_extrema(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    pixels = np.ascontiguousarray(samples)
    return cv2.reduce(pixels, 1, cv2.REDUCE_MIN).ravel(), cv2.reduce(pixels, 1, cv2.REDUCE_MAX).ravel()


def _divider(panel: np.ndarray, step: int) -> tuple[int, float] | None:
    samples = np.ascontiguousarray(panel[:, 4 * step : 12 * step : step])
    gap = max(2, step // 5)
    background = np.maximum(samples[: -2 * gap], samples[2 * gap :])
    contrast = cv2.subtract(samples[gap:-gap], background)
    weakest = cv2.reduce(contrast, 1, cv2.REDUCE_MIN).ravel()
    mean = cv2.reduce(contrast, 1, cv2.REDUCE_AVG).ravel()
    spread = np.ptp(samples, axis=1)
    # Text is uneven along its row. The divider is not.
    even = spread[gap:-gap] < 2 * mean
    hits = np.flatnonzero((weakest > MIN_DIVIDER_CONTRAST) & (mean > MIN_MEAN_DIVIDER_CONTRAST) & even)
    if not hits.size:
        return None
    start = int(hits[0])
    row = start + int(mean[start : start + gap].argmax())
    line = row + gap
    brightness = float(samples[line].mean())
    # Grid lines continue past the midpoint or border on item icons. The header divider does neither.
    continues = brightness - panel[line, 18 * step : 25 * step].mean() < mean[row] / 2
    if continues or max(spread[row], spread[line + gap]) > mean[row] / 2:
        return None
    return line, brightness


def cropped_divider(tooltip: np.ndarray) -> int | None:
    width = tooltip.shape[1]
    divider = _divider(tooltip[:width, :, 1], round(width / 30))
    return divider[0] if divider else None


def _header(green: np.ndarray, span: int, width: int, step: int, gap: int) -> tuple[int, int, int, float] | None:
    # Sample the part shared by all possible header positions, clear of the icon on the right.
    low, high = _row_extrema(green[:, span + step : 20 * step : step])
    rises = cv2.subtract(low[gap:], high[:-gap]).ravel()

    for row in np.flatnonzero(rises > MIN_TOP_CONTRAST):
        y = int(row)
        if y + width // 2 >= len(green):
            break
        peak = y + int(low[y + gap : y + gap + 3 * step].argmax())
        start = max(y, peak - step)
        y = start + int(rises[start : peak + 1].argmax())
        side = green[y + 3 * step : y + 8 * step : step // 2, : span + gap]
        low_side, high_side = _row_extrema(side.T)
        edges = cv2.subtract(low_side[gap:], high_side[:-gap]).ravel()
        x = int(edges.argmax())
        if edges[x] < MIN_SIDE_CONTRAST:
            continue
        start = y + 5 * step
        divider = _divider(green[start : y + width, x:], step)
        if divider is not None:
            line, brightness = divider
            return x, y, start + line, brightness
    return None


def _footer(panel: np.ndarray, step: int, gap: int, brightness: float) -> int | None:
    # The dark end of the item body gives way to a lighter, textured controls panel.
    distance = 2 * gap + 1
    if len(panel) <= distance:
        return None
    # At 720p the divider is thinner than a pixel and blends into the background.
    gamma = log(brightness / 255) / log(DIVIDER_BRIGHTNESS / 255) if step >= MIN_CALIBRATION_STEP else 1
    body_mean, body_peak, footer_mean, footer_peak = (
        255 * (level / 255) ** gamma for level in (MAX_BODY_MEAN, MAX_BODY_PEAK, MIN_FOOTER_MEAN, MAX_FOOTER_PEAK)
    )
    pixels = np.ascontiguousarray(panel[:, 3 * step : 27 * step : 2 * step])
    mean = cv2.reduce(pixels, 1, cv2.REDUCE_AVG).ravel()
    high = cv2.reduce(pixels, 1, cv2.REDUCE_MAX).ravel()
    dark = (mean[:-distance] < body_mean) & (high[:-distance] < body_peak)
    light = (mean[distance:] > footer_mean) & (high[distance:] < footer_peak)
    hits = np.flatnonzero(dark & light)
    if not hits.size:
        return None
    start = int(hits[0]) + distance
    return start + int(mean[start : start + gap + 1].argmax())


def find_descr_with_diagnostics(img: np.ndarray, anchor: tuple[int, int], left: int = 0) -> DescrDetection:
    offsets = get_ui_coordinates().offsets
    width = offsets.item_descr_width
    pad = offsets.item_descr_pad
    # Express sampling positions in 32nds of the scaled tooltip width.
    step = round(width / 32)
    dx, _, span, _ = _relative_search_roi(anchor)
    origin = max(0, anchor[0] - left + dx)
    green = img[:, origin:, 1]
    if green.shape[1] < width or green.shape[0] < width // 2:
        return DescrDetection(found=False, failure_reason="missing_frame")

    gap = max(2, round(width / 130))
    header = _header(green, span, width, step, gap)
    if header is None:
        return DescrDetection(found=False, failure_reason="missing_header")
    x, y, line, brightness = header
    below = line + 3 * step
    footer = _footer(green[below:, x:], step, gap, brightness)
    x += origin
    bottom = None
    end = img.shape[0] - offsets.item_descr_off_bottom_edge
    if footer is not None:
        end = below + footer
        bottom = _feature("footer", x + 2 * step, end - gap, 26 * step, 2 * gap)
    corner = _feature("frame", x, y, pad, pad)
    separator = _feature("divider", x + pad, line - gap, 15 * step, 2 * gap)
    roi = intersect(
        (x + pad, y + pad, width - 2 * pad, end - offsets.item_descr_off_bottom_edge - y),
        (0, 0, img.shape[1], img.shape[0]),
    )
    if roi is not None:
        return DescrDetection(
            found=True,
            cropped_descr=crop(img, roi),
            crop_roi=list(roi),
            top_left_match=corner,
            separator_match=separator,
            bottom_match=bottom,
        )
    return DescrDetection(found=False, failure_reason="invalid_crop")
