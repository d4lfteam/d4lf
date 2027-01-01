from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.perception.matching import TemplateMatch, get_templates
from src.perception.roi import get_center

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.settings import Template


SAMPLED_LINE_THRESHOLD = 0.79
MIN_PATCH_SIZE = 8


def _verify(
    img: np.ndarray, template: Template, x: int, y: int, dx: int, dy: int, threshold: float, *, gray: bool
) -> TemplateMatch | None:
    pixels = template.img_gray if gray else template.img_bgr
    if pixels is None:
        return None
    h, w = pixels.shape[:2]
    left, top = max(0, x - dx), max(0, y - dy)
    patch = img[top : y + h + dy, left : x + w + dx]
    if patch.shape[0] < h or patch.shape[1] < w:
        return None
    converted = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY if gray else cv2.COLOR_BGRA2BGR)
    _, score, _, (u, v) = cv2.minMaxLoc(cv2.matchTemplate(converted, pixels, cv2.TM_CCOEFF_NORMED))
    if score < threshold:
        return None
    region = (left + u, top + v, w, h)
    return TemplateMatch(get_center(region), template.name, list(region), score)


def find_header_line(img: np.ndarray, origin: int, name: str, threshold: float) -> TemplateMatch | None:
    template = get_templates(name)[0]
    pixels = template.img_gray
    if pixels is None:
        return None
    width = pixels.shape[1]
    # Sample the plain part of the divider. Its ornament needs the full-resolution check.
    x = origin + width // 5
    start, stop, step = width // 8, 3 * width // 4, width // 6
    column = img[: img.shape[0] * 9 // 10, x + start : x + stop : step, 1]
    ref = pixels[:, start:stop:step]
    if column.shape[0] < ref.shape[0] or column.shape[1] != ref.shape[1]:
        return None
    scores = cv2.matchTemplate(column, ref, cv2.TM_CCOEFF_NORMED)
    for row in np.flatnonzero(scores > SAMPLED_LINE_THRESHOLD)[:5]:
        if match := _verify(img, template, x, int(row), width // 40, 1, threshold, gray=True):
            return match
    return None


def find_header_corner(
    img: np.ndarray, line: TemplateMatch, names: Sequence[str], threshold: float
) -> TemplateMatch | None:
    x, y = line.region[:2]
    height = img.shape[0]
    left = max(0, x - height * 50 // 2160)
    top = max(0, y - height * 670 // 2160)
    bottom = y - height * 90 // 2160
    if bottom <= top:
        return None
    patch = img[top:bottom, left : x + height * 20 // 2160]
    if min(patch.shape[:2]) < MIN_PATCH_SIZE:
        return None
    small = cv2.resize(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY), None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    for template in get_templates(names):
        pixels = template.img_gray
        if pixels is None or pixels.shape[0] > patch.shape[0] or pixels.shape[1] > patch.shape[1]:
            continue
        reduced = cv2.resize(pixels, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        _, _, _, (u, v) = cv2.minMaxLoc(cv2.matchTemplate(small, reduced, cv2.TM_CCOEFF_NORMED))
        if match := _verify(img, template, left + 4 * u, top + 4 * v, 5, 5, threshold, gray=False):
            return match
    return None
