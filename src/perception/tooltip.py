from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.game_data import ItemRarity
from src.perception.header import find_header_corner, find_header_line
from src.perception.image import crop
from src.perception.matching import SearchConfig, TemplateMatch, get_templates, search
from src.perception.roi import get_center, intersect
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.perception.roi import Rectangle

ITEM_TOP_LEFT_THRESHOLD = 0.80
HEADER_CORNER_THRESHOLD = 0.83
ITEM_BOTTOM_EDGE_THRESHOLD = 0.54
SAMPLED_BOTTOM_EDGE_THRESHOLD = 0.58
SHORT_SEPARATOR_THRESHOLD = 0.85
SHORT_SEPARATOR_TEMPLATES = tuple(
    f"item_seperator_short_{rarity}" for rarity in ("legendary", "magic", "mythic", "rare")
)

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

# Common and set corners sit closer to the slot than their magic and rare lookalikes.
_UNTYPED_CORNERS = ("item_top_left_common", "item_top_left_magic", "item_top_left_set")
CORNERS_BY_RARITY = {
    rarity: tuple(name for name in ITEM_TOP_LEFT_TEMPLATES if name.startswith(f"item_top_left_{rarity.value}"))
    for rarity in ItemRarity
}


@dataclass(frozen=True)
class DescrDetection:
    found: bool
    cropped_descr: np.ndarray | None = None
    crop_roi: list[int] | None = None
    top_left_match: TemplateMatch | None = None
    separator_match: TemplateMatch | None = None
    bottom_match: TemplateMatch | None = None
    failure_reason: str | None = None


def _choose_best_match(matches: list[TemplateMatch], anchor_x: int) -> TemplateMatch:
    return min(matches, key=lambda candidate: (abs(candidate.center[0] - anchor_x), -candidate.score))


def _relative_search_roi(anchor: tuple[int, int]) -> Rectangle:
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
    frame: np.ndarray,
    second: np.ndarray,
    anchor: tuple[int, int],
    detection: DescrDetection,
    left: int = 0,
    rarity: ItemRarity | None = None,
) -> np.ndarray | None:
    markers = (detection.top_left_match, detection.separator_match, detection.bottom_match)
    if (
        frame.shape == second.shape
        and detection.crop_roi is not None
        and all(
            marker is not None and cv2.norm(crop(frame, marker.region), crop(second, marker.region), cv2.NORM_INF) == 0
            for marker in markers
        )
    ):
        return crop(second, detection.crop_roi)
    return find_descr_with_diagnostics(second, anchor, left=left, rarity=rarity).cropped_descr


def _corners(img: np.ndarray, area: Rectangle, rarity: ItemRarity | None) -> list[TemplateMatch]:
    config = SearchConfig(threshold=ITEM_TOP_LEFT_THRESHOLD, roi=area, mode="all")
    if rarity is not None and (matches := search(CORNERS_BY_RARITY[rarity], img, config).matches):
        return matches
    return search(ITEM_TOP_LEFT_TEMPLATES, img, config).matches


def _find_top_left(
    img: np.ndarray, anchor_x: int, relative_roi: Rectangle, rarity: ItemRarity | None
) -> TemplateMatch | None:
    window_width, window_height = get_ui_coordinates().pos.window_dimensions
    x, y, width, height = relative_roi
    roi = intersect((x + anchor_x, y, width, height), (0, 0, window_width, window_height))
    if roi is None:
        return None
    scale = window_height / 2160
    icon = (roi[0] + int(30 * scale), int(140 * scale), int(90 * scale), int(90 * scale))
    band = (roi[0], int(100 * scale), roi[2], int(400 * scale))
    for area in (intersect(roi, icon), intersect(roi, band), roi):
        if area is None:
            continue
        if result := _corners(img, area, rarity):
            return _choose_best_match(result, anchor_x)
    return None


def _corner_above(
    img: np.ndarray, roi: Rectangle, separator: TemplateMatch, rarity: ItemRarity | None
) -> TemplateMatch | None:
    x, y, width, _ = roi
    area = (max(0, x), y, width, separator.region[1] - y)
    matches = _corners(img, area, rarity)
    if not matches:
        return None
    lowest = max(match.center[1] for match in matches)
    nearby = [match for match in matches if lowest - match.center[1] <= match.region[3]]
    return max(nearby, key=lambda match: match.score)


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


def find_edge(
    image: np.ndarray, refs: Sequence[str], area: Rectangle, threshold: float, *, candidates: int
) -> TemplateMatch | None:
    x, y, width, height = (max(0, value) for value in area)
    patch = image[y : y + height, x : x + width]
    if not patch.size:
        return None
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    small = None
    for template in get_templates(refs):
        pixels = template.img_gray
        if pixels is None or gray.shape[0] <= pixels.shape[0] or gray.shape[1] <= pixels.shape[1]:
            continue
        if small is None:
            small = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        score, left, top = _refine(gray, small, pixels, candidates)
        if score >= threshold:
            region = (x + left, y + top, pixels.shape[1], pixels.shape[0])
            return TemplateMatch(center=get_center(region), name=template.name, region=list(region), score=score)

        # Preserve template priority when downsampling hides a thin line.
        result = search(template.name, image, SearchConfig(roi=area, threshold=threshold, use_grayscale=True))
        if result.success:
            return result.matches[0]
    return None


def _refine(gray: np.ndarray, small: np.ndarray, pixels: np.ndarray, candidates: int) -> tuple[float, int, int]:
    reduced = cv2.resize(pixels, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    scores = cv2.matchTemplate(small, reduced, cv2.TM_CCOEFF_NORMED)
    height, width = pixels.shape
    best = (-1.0, 0, 0)
    for _ in range(candidates):
        _, _, _, (u, v) = cv2.minMaxLoc(scores)
        # A second divider can outrank the header at half resolution.
        scores[max(0, v - 4) : v + 5, :] = -1
        left, top = max(0, 2 * u - 8), max(0, 2 * v - 5)
        patch = gray[top : 2 * v + height + 6, left : 2 * u + width + 9]
        _, score, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(patch, pixels, cv2.TM_CCOEFF_NORMED))
        if score > best[0]:
            best = score, left + dx, top + dy
    return best


def _find_bottom_edge(image: np.ndarray, area: Rectangle) -> TemplateMatch | None:
    x, y, width, height = (max(0, value) for value in area)
    column = image[y : y + height, x : x + width]
    template = get_templates(["item_bottom_edge"])[0]
    pixels = template.img_gray
    if pixels is None or column.shape[0] <= pixels.shape[0] or column.shape[1] <= pixels.shape[1]:
        return None
    # The edge is a long horizontal line, so a few columns locate its row.
    step = max(1, get_ui_coordinates().pos.window_dimensions[1] // 135)
    # Copying whole pixels is several times faster than copying their channels one by one.
    samples = np.ascontiguousarray(column[:, ::step].view(f"V{column.shape[2]}")).view(np.uint8)
    sampled = cv2.cvtColor(samples, cv2.COLOR_BGR2GRAY)
    scores = cv2.matchTemplate(sampled, np.ascontiguousarray(pixels[:, ::step]), cv2.TM_CCOEFF_NORMED).max(axis=1)
    # The frame of the stash below a short tooltip can look like a bottom edge, so take the first one.
    row = 0
    while (hits := np.flatnonzero(scores[row:] >= SAMPLED_BOTTOM_EDGE_THRESHOLD)).size:
        row += int(hits[0])
        top = max(0, row - 4)
        patch = cv2.cvtColor(column[top : row + pixels.shape[0] + 4], cv2.COLOR_BGR2GRAY)
        _, score, _, (left, offset) = cv2.minMaxLoc(cv2.matchTemplate(patch, pixels, cv2.TM_CCOEFF_NORMED))
        if score >= ITEM_BOTTOM_EDGE_THRESHOLD:
            region = (x + left, y + top + offset, pixels.shape[1], pixels.shape[0])
            return TemplateMatch(center=get_center(region), name=template.name, region=list(region), score=score)
        row += pixels.shape[0] // 2
    return None


def find_descr_with_diagnostics(
    img: np.ndarray, anchor: tuple[int, int], left: int = 0, rarity: ItemRarity | None = None, *, quick: bool = False
) -> DescrDetection:
    ui_coordinates = get_ui_coordinates()
    item_descr_width = ui_coordinates.offsets.item_descr_width
    item_descr_pad = ui_coordinates.offsets.item_descr_pad
    window_height = ui_coordinates.pos.window_dimensions[1]

    relative = _relative_search_roi(anchor)
    match = separator_match = None
    if left and img.shape[0] == window_height:
        origin = anchor[0] - left + relative[0]
        separator_match = find_header_line(img, origin, SHORT_SEPARATOR_TEMPLATES[0], SHORT_SEPARATOR_THRESHOLD)
        if separator_match is not None:
            preferred = CORNERS_BY_RARITY[rarity] if rarity is not None else _UNTYPED_CORNERS
            names = tuple(dict.fromkeys((*preferred, *ITEM_TOP_LEFT_TEMPLATES)))
            match = find_header_corner(img, separator_match, names, HEADER_CORNER_THRESHOLD)
        if quick and match is None:
            return DescrDetection(found=False, failure_reason="missing_header")
    if match is None:
        separator_match = None
        match = _find_top_left(img, anchor[0] - left, relative, rarity)
    if match is None:
        return DescrDetection(found=False, failure_reason="missing_top_left_border")

    offset_top = int(window_height * 0.03)
    roi_y = match.region[1] + offset_top
    search_height = window_height - roi_y - offset_top
    delta_x = int(item_descr_width * 0.03)
    roi = (match.region[0] - delta_x, roi_y, item_descr_width + 2 * delta_x, search_height)

    header = intersect(
        roi,
        (
            roi[0],
            match.region[1] + window_height * 100 // 2160,
            window_height * 480 // 2160,
            window_height * 550 // 2160,
        ),
    )
    if separator_match is None and header is not None:
        separator_match = find_edge(img, SHORT_SEPARATOR_TEMPLATES, header, SHORT_SEPARATOR_THRESHOLD, candidates=2)
    if separator_match is None:
        separator_match = find_edge(img, SHORT_SEPARATOR_TEMPLATES, roi, SHORT_SEPARATOR_THRESHOLD, candidates=2)
        # A short tooltip opens far below the stash tabs, whose icons can look like its corner.
        if separator_match is not None:
            match = _corner_above(img, (roi[0], match.region[1], roi[2], roi[3]), separator_match, rarity) or match
    if separator_match is None:
        return DescrDetection(found=False, top_left_match=match, failure_reason="missing_separator")

    off_bottom_of_descr = ui_coordinates.offsets.item_descr_off_bottom_edge
    below = separator_match.region[1] + separator_match.region[3]
    bottom_match = _find_bottom_edge(img, (roi[0], below, roi[2], roi[1] + roi[3] - below))
    bottom = bottom_match.center[1] if bottom_match is not None else window_height - off_bottom_of_descr
    crop_roi = intersect(
        (
            match.region[0] + item_descr_pad,
            match.region[1] + item_descr_pad,
            item_descr_width - 2 * item_descr_pad,
            bottom - off_bottom_of_descr - match.region[1],
        ),
        (0, 0, img.shape[1], img.shape[0]),
    )
    if crop_roi is None:
        return DescrDetection(
            found=False,
            top_left_match=match,
            separator_match=separator_match,
            bottom_match=bottom_match,
            failure_reason="invalid_crop",
        )
    return DescrDetection(
        found=True,
        cropped_descr=crop(img, crop_roi),
        crop_roi=list(crop_roi),
        top_left_match=match,
        separator_match=separator_match,
        bottom_match=bottom_match,
    )
