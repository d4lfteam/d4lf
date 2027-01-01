from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import cv2
import numpy as np

from src.game_data import ItemType
from src.perception.tooltip import cropped_divider

if TYPE_CHECKING:
    from src.item import Affix, Item

MIN_SECTION_CONTRAST = 10
MIN_BULLET_CONTRAST = 28
REFERENCE_WIDTH = 720


@dataclass(frozen=True)
class LocatedMarker:
    kind: Literal["affix", "aspect"]
    index: int
    center: tuple[int, int]


@dataclass(frozen=True)
class LocatorResult:
    markers: list[LocatedMarker]
    reliable: bool


@dataclass(frozen=True)
class TooltipRows:
    header: int
    bottom: int
    centers: list[tuple[int, int]]


def _section_end(green: np.ndarray, scale: float, has_inherent: bool) -> int:
    # Full dividers cross both sides of the central ornament. Stop before comparison rows.
    columns = np.rint(np.array([90, 130, 170, 210, 250, 290, 430, 470, 510, 550, 590, 630]) * scale).astype(int)
    samples = np.ascontiguousarray(green[:, columns])
    gap = max(2, round(5 * scale))
    contrast = cv2.subtract(samples[gap:-gap], np.maximum(samples[2 * gap :], samples[: -2 * gap]))
    hits = np.flatnonzero(cv2.reduce(contrast, 1, cv2.REDUCE_MIN).ravel() > MIN_SECTION_CONTRAST)
    if has_inherent and hits.size:
        hits = hits[hits > hits[0] + gap]
    return int(hits[0]) + gap if hits.size else len(green)


def _bullet_centers(green: np.ndarray, top: int, scale: float, seal: bool) -> list[tuple[int, int]]:
    gutter = np.ascontiguousarray(green[:, : round(55 * scale)])
    mask = cv2.threshold(gutter, cv2.mean(gutter)[0] + MIN_BULLET_CONTRAST, 255, cv2.THRESH_BINARY)[1]
    # Project onto the vertical axis so fragmented icons form one band and wrapped text adds no rows.
    projection = cv2.reduce(mask, 1, cv2.REDUCE_MAX)
    bands = cv2.dilate(projection, np.ones((round(5 * scale), 1), np.uint8))
    contours, _ = cv2.findContours(bands, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # The charm slot on a seal has a larger icon than equipment affixes.
    max_width, max_height = (44, 50) if seal else (32, 42)
    centers = []
    for contour in contours:
        _, start, _, height = cv2.boundingRect(contour)
        if not 13 * scale < height < max_height * scale:
            continue
        x, y, w, h = cv2.boundingRect(mask[start : start + height])
        # Exclude sockets, unindented stats and the branching weapon damage lines.
        if x + w < gutter.shape[1] and w <= max_width * scale:
            centers.append((x + w // 2, top + start + y + h // 2))
    return sorted(centers, key=lambda point: point[1])


def find_rows(tooltip_image: np.ndarray, item: Item) -> TooltipRows | None:
    header = cropped_divider(tooltip_image)
    if header is None:
        return None
    scale = tooltip_image.shape[1] / REFERENCE_WIDTH
    top = header + round(30 * scale)
    green = tooltip_image[top:, :, 1]
    end = _section_end(green, scale, bool(item.inherent))
    centers = _bullet_centers(green[:end], top, scale, item.item_type == ItemType.HoradricSeal)
    return TooltipRows(header, top + end, centers)


def locate_affix_markers(
    *, tooltip_image: np.ndarray, item: Item, matched_affixes: list[Affix], aspect_matched: bool = False
) -> LocatorResult:
    if not matched_affixes and not aspect_matched:
        return LocatorResult([], reliable=True)

    affixes = item.inherent + item.affixes
    rows = find_rows(tooltip_image, item)
    if rows is None or len(rows.centers) != len(affixes) + int(item.aspect is not None):
        return LocatorResult([], reliable=False)

    # Identical rolls can appear on several rows. Select the objects matched by the filter.
    matched_ids = {id(affix) for affix in matched_affixes}
    markers = [
        LocatedMarker("affix", index, center)
        for index, (affix, center) in enumerate(zip(affixes, rows.centers, strict=False))
        if id(affix) in matched_ids
    ]
    if aspect_matched:
        markers.append(LocatedMarker("aspect", 0, rows.centers[-1]))
    return LocatorResult(markers, reliable=True)
