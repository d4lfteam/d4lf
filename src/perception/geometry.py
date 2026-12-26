from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from src.perception.tooltip import texture

if TYPE_CHECKING:
    import numpy as np

    from src.item import Affix, Item
    from src.perception.matching.models import TemplateMatch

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

FailureReason = Literal["missing_separator", "insufficient_affix_rows", "missing_aspect_marker"]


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
    affix_bullets: texture.BulletSearchTrace | None = None
    aspect_bullets: texture.BulletSearchTrace | None = None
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
    return _locate_affix_markers_core(tooltip_image, item, matched_affixes, aspect_matched, short_separator_match, None)


def locate_affix_markers_with_diagnostics(
    *,
    tooltip_image: np.ndarray,
    item: Item,
    matched_affixes: list[Affix],
    aspect_matched: bool = False,
    short_separator_match: TemplateMatch | None = None,
) -> DiagnosticLocatorResult:
    diagnostics = LocatorDiagnostics()
    result = _locate_affix_markers_core(
        tooltip_image, item, matched_affixes, aspect_matched, short_separator_match, diagnostics
    )
    return DiagnosticLocatorResult(result, diagnostics)


def _locate_affix_markers_core(
    tooltip_image: np.ndarray,
    item: Item,
    matched_affixes: list[Affix],
    aspect_matched: bool,
    short_separator_match: TemplateMatch | None,
    diagnostics: LocatorDiagnostics | None,
) -> LocatorResult:
    if not matched_affixes and not aspect_matched:
        return LocatorResult(markers=[], reliable=True)

    all_markers = _locate_tts_guided_template(
        tooltip_image, item, matched_affixes, aspect_matched, short_separator_match, diagnostics
    )
    if all_markers is None:
        return LocatorResult(markers=[], reliable=False)

    selected = _select_requested_markers(item, matched_affixes, aspect_matched, all_markers)
    reliable = not aspect_matched or any(marker.kind == "aspect" for marker in selected)
    if diagnostics is not None:
        diagnostics.all_markers = all_markers
        diagnostics.selected_markers = selected
        if not reliable:
            diagnostics.failure_reason = "missing_aspect_marker"
    return LocatorResult(markers=selected if reliable else [], reliable=reliable)


def _locate_tts_guided_template(
    tooltip_image: np.ndarray,
    item: Item,
    matched_affixes: list[Affix],
    aspect_matched: bool,
    short_separator_match: TemplateMatch | None,
    diagnostics: LocatorDiagnostics | None,
) -> list[LocatedMarker] | None:
    separator_match = (
        short_separator_match if short_separator_match is not None else texture.find_seperator_short(tooltip_image)
    )
    if separator_match is None:
        if diagnostics is not None:
            diagnostics.failure_reason = "missing_separator"
        return None

    if diagnostics is not None:
        diagnostics.separator = separator_match
    markers: list[LocatedMarker] = []

    long_separator_match = texture.find_seperator_long(
        tooltip_image, separator_match, match_index=1 if item.inherent else 0
    )
    if diagnostics is not None:
        diagnostics.long_separator = long_separator_match

    if matched_affixes:
        expected_affix_rows = len(item.inherent) + len(item.affixes)
        if diagnostics is not None:
            diagnostics.affix_bullets = texture.BulletSearchTrace()
        affix_bullets = texture.find_bullets_for_templates(
            tooltip_image,
            separator_match,
            _AFFIX_BULLET_TEMPLATE_REFS,
            expected_count=expected_affix_rows,
            max_y=long_separator_match.region[1] if long_separator_match is not None else None,
            trace=diagnostics.affix_bullets if diagnostics is not None else None,
        )
        if len(affix_bullets) < expected_affix_rows:
            if diagnostics is not None:
                diagnostics.failure_reason = "insufficient_affix_rows"
            return None

        markers.extend(
            LocatedMarker(kind="affix", index=index, center=match.center, confidence=match.score)
            for index, match in enumerate(affix_bullets[:expected_affix_rows])
        )

    if aspect_matched and item.aspect is not None:
        if diagnostics is not None:
            diagnostics.aspect_bullets = texture.BulletSearchTrace()
        aspect_bullets = texture.find_bullets_for_templates(
            tooltip_image,
            separator_match,
            _ASPECT_BULLET_TEMPLATE_REFS,
            expected_count=1,
            trace=diagnostics.aspect_bullets if diagnostics is not None else None,
        )
        if aspect_bullets:
            best_match = max(aspect_bullets, key=lambda match: match.score)
            markers.append(LocatedMarker(kind="aspect", index=0, center=best_match.center, confidence=best_match.score))

    return markers


def _select_requested_markers(
    item: Item, matched_affixes: list[Affix], aspect_matched: bool, markers: list[LocatedMarker]
) -> list[LocatedMarker]:
    requested_affix_rows = _requested_affix_rows(item, matched_affixes)
    selected = [marker for marker in markers if marker.kind == "affix" and marker.index in requested_affix_rows]
    if aspect_matched:
        selected.extend(marker for marker in markers if marker.kind == "aspect" and marker.index == 0)
    return selected


def _requested_affix_rows(item: Item, matched_affixes: list[Affix]) -> set[int]:
    rows = item.inherent + item.affixes
    return {row_index for affix in matched_affixes if (row_index := _affix_row_index(rows, affix)) is not None}


def _affix_row_index(rows: list[Affix], affix: Affix) -> int | None:
    for index, item_affix in enumerate(rows):
        if item_affix is affix:
            return index
    for index, item_affix in enumerate(rows):
        if item_affix == affix:
            return index
    return None
