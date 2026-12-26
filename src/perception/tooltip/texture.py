import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.perception.matching.config import SearchConfig
from src.perception.matching.engine import search
from src.perception.tooltip.edges import find_edge
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    import numpy as np

    from src.perception.matching.config import SearchMode
    from src.perception.matching.models import TemplateMatch

_LONG_SEPARATOR_TEMPLATE_REFS = [
    "item_seperator_long_legendary",
    "item_seperator_long_magic",
    "item_seperator_long_mythic",
    "item_seperator_long_rare",
]
_SHORT_SEPARATOR_TEMPLATE_REFS = [
    "item_seperator_short_legendary",
    "item_seperator_short_magic",
    "item_seperator_short_mythic",
    "item_seperator_short_rare",
]

MIN_SEPARATOR_SEARCH_WIDTH = 60
ITEM_SEP_SHORT_THRESHOLD = 0.85
ITEM_SEP_LONG_THRESHOLD = 0.7
BULLET_THRESHOLD = 0.75
DUPLICATE_MATCH_MAX_DISTANCE_PX = 10


@dataclass
class BulletSearchTrace:
    raw: list[TemplateMatch] = field(default_factory=list)
    rejected_outliers: list[TemplateMatch] = field(default_factory=list)
    rejected_duplicates: list[TemplateMatch] = field(default_factory=list)
    accepted: list[TemplateMatch] = field(default_factory=list)


def find_seperator_short(
    img_item_descr: np.ndarray, *, roi: list[int] | None = None, mode: SearchMode = "all"
) -> TemplateMatch | None:
    if roi is None:
        roi = [
            0,
            int(get_ui_coordinates().offsets.find_seperator_short_offset_top / 5),
            img_item_descr.shape[1],
            get_ui_coordinates().offsets.find_seperator_short_offset_top,
        ]
    if mode == "first":
        return find_edge(img_item_descr, _SHORT_SEPARATOR_TEMPLATE_REFS, roi, ITEM_SEP_SHORT_THRESHOLD, candidates=2)
    if not (
        sep_short := search(
            ref=_SHORT_SEPARATOR_TEMPLATE_REFS,
            inp_img=img_item_descr,
            config=SearchConfig(
                threshold=ITEM_SEP_SHORT_THRESHOLD, roi=roi, use_grayscale=True, mode=mode, use_parallel=False
            ),
        )
    ).success:
        return None
    return min(sep_short.matches, key=lambda match: match.center[1])


def find_seperator_long(
    img_item_descr: np.ndarray, short_separator_match: TemplateMatch, match_index: int = 0
) -> TemplateMatch | None:
    roi = [
        0,
        short_separator_match.center[1],
        img_item_descr.shape[1],
        img_item_descr.shape[0] - short_separator_match.center[1],
    ]
    width = roi[2]
    center_band = [width * 270 // 720, roi[1], width * 160 // 720, roi[3]]
    for area in (center_band, roi) if center_band[2] > MIN_SEPARATOR_SEARCH_WIDTH else (roi,):
        result = search(
            _LONG_SEPARATOR_TEMPLATE_REFS,
            img_item_descr,
            SearchConfig(threshold=ITEM_SEP_LONG_THRESHOLD, roi=area, use_grayscale=True, mode="all"),
        )
        matches = sorted(_dedupe_matches(result.matches), key=lambda match: match.region[1])
        if len(matches) > match_index:
            return matches[match_index]
    return None


def _filter_outliers(template_matches: list[TemplateMatch]) -> list[TemplateMatch]:
    target_center_x = min(tm.center[0] for tm in template_matches)
    return [tm for tm in template_matches if abs(tm.center[0] - target_center_x) < 1.2 * tm.region[2]]


def _dedupe_matches(template_matches: list[TemplateMatch]) -> list[TemplateMatch]:
    matches_dict = {}
    for match in template_matches:
        for center, existing_match in matches_dict.items():
            if math.dist(center, match.center) <= DUPLICATE_MATCH_MAX_DISTANCE_PX:
                if match.score > existing_match.score:
                    matches_dict[center] = match
                break
        else:
            matches_dict[match.center] = match
    return list(matches_dict.values())


def find_bullets_for_templates(
    img_item_descr: np.ndarray,
    sep_short_match: TemplateMatch,
    template_list: list[str],
    expected_count: int | None = None,
    max_y: int | None = None,
    *,
    trace: BulletSearchTrace | None = None,
) -> list[TemplateMatch]:
    top = sep_short_match.center[1]
    bottom = img_item_descr.shape[0]
    if max_y is not None:
        bottom = min(max_y, bottom)
    full_width = get_ui_coordinates().offsets.find_bullet_points_width

    def has_expected_bullet_rows(matches: list[TemplateMatch]) -> bool:
        return expected_count is not None and len(_dedupe_matches(_filter_outliers(matches))) >= expected_count

    def scan(width: int) -> list[TemplateMatch]:
        return search(
            template_list,
            img_item_descr,
            SearchConfig(
                threshold=BULLET_THRESHOLD,
                roi=[0, top, width, bottom - top],
                use_grayscale=True,
                mode="all",
                stop_condition=has_expected_bullet_rows if expected_count is not None else None,
            ),
        ).matches

    raw = scan(full_width * 66 // 150) if expected_count is not None else []
    if not raw or not has_expected_bullet_rows(raw):
        raw = scan(full_width)
    if not raw:
        return []

    filtered = _filter_outliers(raw)
    accepted = sorted(_dedupe_matches(filtered), key=lambda match: match.center[1])
    if trace is not None:
        filtered_ids = {id(match) for match in filtered}
        accepted_ids = {id(match) for match in accepted}
        trace.raw = raw
        trace.rejected_outliers = [match for match in raw if id(match) not in filtered_ids]
        trace.rejected_duplicates = [match for match in filtered if id(match) not in accepted_ids]
        trace.accepted = accepted
    return accepted
