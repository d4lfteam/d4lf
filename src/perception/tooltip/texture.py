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


def find_bullets_for_templates(
    img_item_descr: np.ndarray,
    sep_short_match: TemplateMatch,
    template_list: list[str],
    expected_count: int | None = None,
    max_y: int | None = None,
) -> list[TemplateMatch]:
    return find_bullets_for_templates_traced(img_item_descr, sep_short_match, template_list, expected_count, max_y)[0]


def _filter_outliers(template_matches: list[TemplateMatch]) -> list[TemplateMatch]:
    target_center_x = min(tm.center[0] for tm in template_matches)
    return [tm for tm in template_matches if abs(tm.center[0] - target_center_x) < 1.2 * tm.region[2]]


def _dedupe_matches(template_matches: list[TemplateMatch]) -> list[TemplateMatch]:
    matches_dict = {}
    for match in template_matches:
        match_exists = False
        for center, existing_match in matches_dict.items():
            if (
                math.sqrt((center[0] - match.center[0]) ** 2 + (center[1] - match.center[1]) ** 2)
                <= DUPLICATE_MATCH_MAX_DISTANCE_PX
            ):
                if match.score > existing_match.score:
                    matches_dict[center] = match
                match_exists = True
                break
        if not match_exists:
            matches_dict[match.center] = match
    return list(matches_dict.values())


def _filter_and_dedupe_matches(
    template_matches: list[TemplateMatch],
) -> tuple[list[TemplateMatch], list[TemplateMatch]]:
    filtered_matches = _filter_outliers(template_matches)
    return filtered_matches, _dedupe_matches(filtered_matches)


def find_bullets_for_templates_traced(
    img_item_descr: np.ndarray,
    sep_short_match: TemplateMatch,
    template_list: list[str],
    expected_count: int | None = None,
    max_y: int | None = None,
) -> tuple[list[TemplateMatch], BulletSearchTrace]:
    img_height = img_item_descr.shape[0]
    bottom_y = min(max_y, img_height) if max_y is not None else img_height
    roi_bullets = [
        0,
        sep_short_match.center[1],
        get_ui_coordinates().offsets.find_bullet_points_width,
        bottom_y - sep_short_match.center[1],
    ]

    def has_expected_bullet_rows(matches: list[TemplateMatch]) -> bool:
        return expected_count is not None and len(_filter_and_dedupe_matches(matches)[1]) >= expected_count

    def scan(width: int) -> list[TemplateMatch]:
        return search(
            template_list,
            img_item_descr,
            SearchConfig(
                threshold=BULLET_THRESHOLD,
                roi=[*roi_bullets[:2], width, roi_bullets[3]],
                use_grayscale=True,
                mode="all",
                stop_condition=has_expected_bullet_rows if expected_count is not None else None,
            ),
        ).matches

    full_width = roi_bullets[2]
    raw = scan(full_width * 66 // 150) if expected_count is not None else []
    if not raw or not has_expected_bullet_rows(raw):
        raw = scan(full_width)
    if not raw:
        return [], BulletSearchTrace()

    after_outlier_filter, after_dedupe = _filter_and_dedupe_matches(raw)
    accepted = sorted(after_dedupe, key=lambda m: m.center[1])
    accepted_ids = {id(match) for match in after_outlier_filter}
    deduped_ids = {id(match) for match in after_dedupe}
    trace = BulletSearchTrace(
        raw=raw,
        rejected_outliers=[match for match in raw if id(match) not in accepted_ids],
        rejected_duplicates=[match for match in after_outlier_filter if id(match) not in deduped_ids],
        accepted=accepted,
    )
    return accepted, trace
