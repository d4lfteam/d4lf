from typing import TYPE_CHECKING

import cv2

from src.perception.matching import SearchConfig, TemplateMatch, search
from src.perception.matching.resources import process_template_refs
from src.perception.roi import get_center

if TYPE_CHECKING:
    import numpy as np


def find_edge(
    image: np.ndarray,
    refs: list[str],
    area: list[int] | tuple[int, int, int, int],
    threshold: float,
    *,
    candidates: int,
) -> TemplateMatch | None:
    x, y, width, height = (max(0, int(value)) for value in area)
    patch = image[y : y + height, x : x + width]
    if not patch.size:
        return None
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    small = None
    for template in process_template_refs(refs):
        pixels = template.img_gray
        if pixels is None or gray.shape[0] <= pixels.shape[0] or gray.shape[1] <= pixels.shape[1]:
            continue
        if small is None:
            small = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        match = _refine(gray, small, pixels, candidates)
        if match is not None and match[0] >= threshold:
            score, left, top = match
            region = (x + left, y + top, pixels.shape[1], pixels.shape[0])
            return TemplateMatch(center=get_center(region), name=template.name, region=list(region), score=score)

        # Preserve template priority when downsampling hides a thin line.
        result = search(template.name, image, SearchConfig(roi=area, threshold=threshold, use_grayscale=True))
        if result.success:
            return result.matches[0]
    return None


def _refine(gray: np.ndarray, small: np.ndarray, pixels: np.ndarray, candidates: int) -> tuple[float, int, int] | None:
    reduced = cv2.resize(pixels, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    scores = cv2.matchTemplate(small, reduced, cv2.TM_CCOEFF_NORMED)
    height, width = pixels.shape
    best = None
    for _ in range(candidates):
        _, _, _, (u, v) = cv2.minMaxLoc(scores)
        # A second divider can outrank the header at half resolution.
        scores[max(0, v - 4) : v + 5, :] = -1
        left, top = max(0, 2 * u - 8), max(0, 2 * v - 5)
        patch = gray[top : 2 * v + height + 6, left : 2 * u + width + 9]
        _, score, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(patch, pixels, cv2.TM_CCOEFF_NORMED))
        if best is None or score > best[0]:
            best = score, left + dx, top + dy
    return best
