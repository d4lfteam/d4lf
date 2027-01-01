import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from src.perception.matching import SearchConfig, TemplateMatch, search
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    import numpy as np

    from src.item import Affix, Item

SHORT_SEPARATOR_THRESHOLD = 0.85
SHORT_SEPARATOR_TEMPLATES = tuple(
    f"item_seperator_short_{rarity}" for rarity in ("legendary", "magic", "mythic", "rare")
)

_AFFIX_BULLET_TEMPLATE_REFS = [
    "affix_bullet_point_1",
    "affix_bullet_point_1_medium",
    "affix_bullet_point_2",
    "affix_bullet_point_2_medium",
    "greater_affix_bullet_point_1",
    "greater_affix_bullet_point_1_medium",
    "greater_affix_bullet_point_1080p_special",
    "greater_affix_bullet_point_masterworked",
    "greater_affix_bullet_point_masterworked_medium",
    "greater_affix_bullet_point_masterworked_medium_1080p_special",
    "masterworking_affix_bullet",
    "masterworking_affix_bullet_2",
    "masterworking_affix_bullet_2_medium",
    "masterworking_affix_bullet_medium",
    "masterworking_affix_bullet_medium_1080p_special",
    "rerolled_bullet_point_1",
    "rerolled_bullet_point_1_medium",
    "rerolled_bullet_point_2",
    "rerolled_bullet_point_2_medium",
    "seal_set_bullet_point",
    "seal_set_bullet_point_1080p_special",
    "seal_set_bullet_point_medium",
    "seal_set_bullet_point_medium_1080p_special",
    *(f"tempered_affix_bullet_point_{i}{suffix}" for i in range(1, 7) for suffix in ("", "_medium")),
]
_ASPECT_BULLET_TEMPLATE_REFS = [
    "legendary_bullet_point",
    "legendary_bullet_point_medium",
    "mythic_bullet_point",
    "mythic_bullet_point_1080p_special",
    "mythic_bullet_point_medium",
    "mythic_bullet_point_medium_1080p_special",
    "unique_bullet_point",
    "unique_bullet_point_medium",
]

_LONG_SEPARATOR_TEMPLATE_REFS = [f"item_seperator_long_{rarity}" for rarity in ("legendary", "magic", "mythic", "rare")]

MIN_SEPARATOR_SEARCH_WIDTH = 60
ITEM_SEP_LONG_THRESHOLD = 0.7
BULLET_THRESHOLD = 0.75
DUPLICATE_MATCH_MAX_DISTANCE_PX = 10

FailureReason = Literal["missing_separator", "insufficient_affix_rows", "missing_aspect_marker"]


@dataclass
class BulletSearchTrace:
    raw: list[TemplateMatch] = field(default_factory=list)
    rejected_outliers: list[TemplateMatch] = field(default_factory=list)
    rejected_duplicates: list[TemplateMatch] = field(default_factory=list)
    accepted: list[TemplateMatch] = field(default_factory=list)


@dataclass(frozen=True)
class LocatedMarker:
    kind: str
    index: int
    center: tuple[int, int]
    confidence: float


@dataclass(frozen=True)
class LocatorResult:
    markers: list[LocatedMarker]
    reliable: bool


@dataclass
class LocatorDiagnostics:
    separator: TemplateMatch | None = None
    long_separator: TemplateMatch | None = None
    affix_bullets: BulletSearchTrace | None = None
    aspect_bullets: BulletSearchTrace | None = None
    all_markers: list[LocatedMarker] | None = None
    selected_markers: list[LocatedMarker] = field(default_factory=list)
    failure_reason: FailureReason | None = None


@dataclass(frozen=True)
class DiagnosticLocatorResult:
    result: LocatorResult
    diagnostics: LocatorDiagnostics


def locate_affix_markers(
    *,
    tooltip_image: np.ndarray,
    item: Item,
    matched_affixes: list[Affix],
    aspect_matched: bool = False,
    short_separator_match: TemplateMatch | None = None,
) -> LocatorResult:
    return locate_affix_markers_with_diagnostics(
        tooltip_image=tooltip_image,
        item=item,
        matched_affixes=matched_affixes,
        aspect_matched=aspect_matched,
        short_separator_match=short_separator_match,
    ).result


def locate_affix_markers_with_diagnostics(
    *,
    tooltip_image: np.ndarray,
    item: Item,
    matched_affixes: list[Affix],
    aspect_matched: bool = False,
    short_separator_match: TemplateMatch | None = None,
) -> DiagnosticLocatorResult:
    diagnostics = LocatorDiagnostics()

    def failed(reason: FailureReason) -> DiagnosticLocatorResult:
        diagnostics.failure_reason = reason
        return DiagnosticLocatorResult(LocatorResult(markers=[], reliable=False), diagnostics)

    if not matched_affixes and not aspect_matched:
        return DiagnosticLocatorResult(LocatorResult(markers=[], reliable=True), diagnostics)

    separator = short_separator_match or find_seperator_short(tooltip_image)
    if separator is None:
        return failed("missing_separator")
    diagnostics.separator = separator
    long_separator = find_seperator_long(tooltip_image, separator, match_index=1 if item.inherent else 0)
    diagnostics.long_separator = long_separator

    markers: list[LocatedMarker] = []
    rows = item.inherent + item.affixes
    if matched_affixes:
        diagnostics.affix_bullets = find_bullets_for_templates(
            tooltip_image,
            separator,
            _AFFIX_BULLET_TEMPLATE_REFS,
            expected_count=len(rows),
            max_y=long_separator.region[1] if long_separator is not None else None,
        )
        bullets = diagnostics.affix_bullets.accepted
        if len(bullets) < len(rows):
            return failed("insufficient_affix_rows")
        markers.extend(
            LocatedMarker("affix", index, match.center, match.score) for index, match in enumerate(bullets[: len(rows)])
        )

    if aspect_matched and item.aspect is not None:
        diagnostics.aspect_bullets = find_bullets_for_templates(
            tooltip_image, separator, _ASPECT_BULLET_TEMPLATE_REFS, expected_count=1
        )
        if aspects := diagnostics.aspect_bullets.accepted:
            best = max(aspects, key=lambda match: match.score)
            markers.append(LocatedMarker("aspect", 0, best.center, best.score))

    # Identical rolls can appear on several rows, so compare the affix objects rather than their values.
    matched_ids = {id(affix) for affix in matched_affixes}
    selected = [marker for marker in markers if marker.kind == "aspect" or id(rows[marker.index]) in matched_ids]
    diagnostics.all_markers = markers
    diagnostics.selected_markers = selected
    if aspect_matched and not any(marker.kind == "aspect" for marker in selected):
        return failed("missing_aspect_marker")
    return DiagnosticLocatorResult(LocatorResult(markers=selected, reliable=True), diagnostics)


def find_seperator_short(tooltip: np.ndarray) -> TemplateMatch | None:
    offset_top = get_ui_coordinates().offsets.find_seperator_short_offset_top
    result = search(
        SHORT_SEPARATOR_TEMPLATES,
        tooltip,
        SearchConfig(
            threshold=SHORT_SEPARATOR_THRESHOLD,
            roi=(0, offset_top // 5, tooltip.shape[1], offset_top),
            use_grayscale=True,
            mode="all",
            use_parallel=False,
        ),
    )
    return min(result.matches, key=lambda match: match.center[1], default=None)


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
    target_center_x = min((tm.center[0] for tm in template_matches), default=0)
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
    tooltip: np.ndarray,
    short_separator: TemplateMatch,
    template_list: list[str],
    *,
    expected_count: int,
    max_y: int | None = None,
) -> BulletSearchTrace:
    top = short_separator.center[1]
    bottom = tooltip.shape[0] if max_y is None else min(max_y, tooltip.shape[0])
    full_width = get_ui_coordinates().offsets.find_bullet_points_width

    def has_expected_bullet_rows(matches: list[TemplateMatch]) -> bool:
        return len(_dedupe_matches(_filter_outliers(matches))) >= expected_count

    raw: list[TemplateMatch] = []
    for width in (full_width * 66 // 150, full_width):
        config = SearchConfig(
            threshold=BULLET_THRESHOLD,
            roi=(0, top, width, bottom - top),
            use_grayscale=True,
            mode="all",
            stop_condition=has_expected_bullet_rows,
        )
        raw = search(template_list, tooltip, config).matches
        if has_expected_bullet_rows(raw):
            break

    filtered = _filter_outliers(raw)
    accepted = sorted(_dedupe_matches(filtered), key=lambda match: match.center[1])
    filtered_ids = {id(match) for match in filtered}
    accepted_ids = {id(match) for match in accepted}
    return BulletSearchTrace(
        raw=raw,
        rejected_outliers=[match for match in raw if id(match) not in filtered_ids],
        rejected_duplicates=[match for match in filtered if id(match) not in accepted_ids],
        accepted=accepted,
    )
