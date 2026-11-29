"""Orchestrate template matching against a supplied image."""

from typing import TYPE_CHECKING

from src.perception.matching.resources import process_template_refs, resolve_color_match, resolve_roi
from src.perception.roi import get_center

from .executor import find_matches_for_templates
from .models import SearchResult, TemplateMatch

if TYPE_CHECKING:
    import numpy as np

    from src.settings import Template

    from .config import SearchConfig
    from .models import TemplateReferences


def _collect_matches(templates: list[Template], img: np.ndarray, config: SearchConfig) -> list[TemplateMatch]:
    matches: list[TemplateMatch] = []
    if config.stop_condition is not None and config.stop_condition(matches):
        return matches
    image_matches = find_matches_for_templates(
        templates, img, config, resolve_roi(config.roi), resolve_color_match(config.color_match)
    )
    for template, template_matches in zip(templates, image_matches, strict=True):
        for image_match in template_matches:
            region = image_match.region
            matches.append(
                TemplateMatch(
                    center=get_center(region), name=template.name, region=list(region), score=image_match.score
                )
            )
            if config.mode == "first" or (config.stop_condition is not None and config.stop_condition(matches)):
                return matches
    return matches


def search(ref: TemplateReferences, inp_img: np.ndarray, config: SearchConfig) -> SearchResult:
    """Search for templates in an image; matches are ordered by descending score."""
    matches = _collect_matches(process_template_refs(ref), inp_img, config)
    return SearchResult(matches=sorted(matches, key=lambda match: match.score, reverse=True), success=bool(matches))
