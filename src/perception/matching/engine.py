from typing import TYPE_CHECKING

import cv2

from src.perception.matching.resources import named_roi, process_template_refs
from src.perception.roi import get_center

from .executor import find_matches_for_templates
from .models import SearchResult, TemplateMatch

if TYPE_CHECKING:
    import numpy as np

    from src.settings import Template

    from .config import SearchConfig
    from .models import TemplateReferences


BGRA_CHANNELS = 4


def _collect_matches(templates: list[Template], img: np.ndarray, config: SearchConfig) -> list[TemplateMatch]:
    matches: list[TemplateMatch] = []
    roi = named_roi(config.roi) if isinstance(config.roi, str) else config.roi
    x = y = 0
    if len(templates) > 1:
        if roi is not None:
            x, y, width, height = (max(0, int(value)) for value in roi)
            img = img[y : y + height, x : x + width]
            roi = None
        if not img.size:
            return matches
        # Captured frames have a fourth byte per pixel. Pack the search area once for all workers.
        if config.use_grayscale:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        elif img.shape[2] == BGRA_CHANNELS:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    image_matches = find_matches_for_templates(templates, img, config, roi)
    for template, template_matches in zip(templates, image_matches, strict=True):
        for image_match in template_matches:
            left, top, width, height = image_match.region
            region = (left + x, top + y, width, height)
            matches.append(
                TemplateMatch(
                    center=get_center(region), name=template.name, region=list(region), score=image_match.score
                )
            )
            if config.mode == "first" or (config.stop_condition is not None and config.stop_condition(matches)):
                return matches
    return matches


def search(ref: TemplateReferences, inp_img: np.ndarray, config: SearchConfig) -> SearchResult:
    matches = _collect_matches(process_template_refs(ref), inp_img, config)
    matches.sort(key=lambda match: match.score, reverse=True)
    return SearchResult(matches)
