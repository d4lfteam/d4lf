import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import cv2
import numpy as np

from src.perception.roi import get_center
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from src.settings import Template

LOGGER = logging.getLogger(__name__)
BGRA_CHANNELS = 4
_POOL = ThreadPoolExecutor(max_workers=12, thread_name_prefix="Template")


@dataclass
class TemplateMatch:
    center: tuple[int, int]
    name: str
    region: list[int]
    score: float = -1.0


@dataclass
class SearchResult:
    matches: list[TemplateMatch] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return bool(self.matches)


@dataclass(frozen=True, slots=True)
class SearchConfig:
    threshold: float = 0.7
    roi: Sequence[int] | None = None
    use_grayscale: bool = False
    mode: Literal["first", "all"] = "first"
    use_parallel: bool = True
    stop_condition: Callable[[list[TemplateMatch]], bool] | None = None


def get_templates(refs: str | Sequence[str]) -> list[Template]:
    catalog = get_ui_coordinates().templates
    templates: list[Template] = []
    for name in [refs] if isinstance(refs, str) else refs:
        if (template := catalog.get(name.lower())) is not None:
            templates.append(template)
        else:
            LOGGER.warning(f"Template not defined: {name}")
    return templates


def find_template(
    template: Template, img: np.ndarray, config: SearchConfig, origin: tuple[int, int] = (0, 0)
) -> list[TemplateMatch]:
    pixels = template.img_gray if config.use_grayscale else template.img_bgr
    if pixels is None or img.shape[0] <= pixels.shape[0] or img.shape[1] <= pixels.shape[1]:
        return []
    scores = cv2.matchTemplate(img, pixels, cv2.TM_CCOEFF_NORMED, mask=template.alpha_mask)
    if template.alpha_mask is not None:
        scores[~np.isfinite(scores)] = 0
    height, width = pixels.shape[:2]
    matches: list[TemplateMatch] = []
    while True:
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score < config.threshold:
            break
        region = (x + origin[0], y + origin[1], width, height)
        matches.append(TemplateMatch(get_center(region), template.name, list(region), score))
        if config.mode == "first":
            break
        cv2.rectangle(scores, (x - width // 2, y - height // 2), (x + width, y + height), (0, 0, 0), -1)
    return matches


def match_grayscale_regions(ref: str, regions: list[np.ndarray], threshold: float) -> list[bool]:
    template = get_templates(ref)[0]
    config = SearchConfig(threshold, use_grayscale=True)
    return list(
        _POOL.map(
            lambda region: bool(find_template(template, cv2.cvtColor(region, cv2.COLOR_BGR2GRAY), config)), regions
        )
    )


def _first_parallel(
    templates: list[Template], worker: Callable[[Template], list[TemplateMatch]]
) -> list[list[TemplateMatch]]:
    futures = [_POOL.submit(worker, template) for template in templates]
    pending = set(futures)
    while pending:
        done, pending = wait(pending, return_when=FIRST_COMPLETED)
        # A simultaneous completion has no meaningful completion order. Use template order for that tie.
        for future in futures:
            if future in done and (matches := future.result()):
                for pending_future in pending:
                    pending_future.cancel()
                return [matches]
    return []


def _find_templates(
    templates: list[Template], img: np.ndarray, config: SearchConfig, origin: tuple[int, int]
) -> Iterable[list[TemplateMatch]]:
    def worker(template: Template) -> list[TemplateMatch]:
        return find_template(template, img, config, origin)

    if not config.use_parallel or len(templates) <= 1:
        return map(worker, templates)
    if config.mode == "first" and config.stop_condition is None:
        return _first_parallel(templates, worker)
    # Preserve template order while limiting speculative work when enough rows may be found early.
    return _POOL.map(worker, templates, buffersize=4 if config.stop_condition is not None else None)


def _collect_matches(refs: str | Sequence[str], img: np.ndarray, config: SearchConfig) -> list[TemplateMatch]:
    x = y = 0
    if config.roi is not None:
        x, y, width, height = (max(0, value) for value in config.roi)
        img = img[y : y + height, x : x + width]
    if not img.size:
        return []
    # Captured frames have a fourth byte per pixel. Pack the search area once for all workers.
    if config.use_grayscale:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    elif img.shape[2] == BGRA_CHANNELS:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    matches: list[TemplateMatch] = []
    for template_matches in _find_templates(get_templates(refs), img, config, (x, y)):
        for match in template_matches:
            matches.append(match)
            if config.mode == "first" or (config.stop_condition is not None and config.stop_condition(matches)):
                return matches
    return matches


def search(ref: str | Sequence[str], inp_img: np.ndarray, config: SearchConfig) -> SearchResult:
    matches = _collect_matches(ref, inp_img, config)
    matches.sort(key=lambda match: match.score, reverse=True)
    return SearchResult(matches)
