from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

import numpy as np

from src.item import ASPECT_UPGRADES_LABEL, FilterResult

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.item import Affix, Item
    from src.perception import LocatorResult

Point = tuple[int, int]
ItemRoi = tuple[int, int, int, int]


def select_target_center(
    mouse_position: Sequence[int | float] | np.ndarray,
    possible_centers: np.ndarray,
    possible_vendor_centers: np.ndarray,
    *,
    is_in_shop: bool,
) -> Point:
    centers = possible_vendor_centers if is_in_shop else possible_centers
    x, y = centers[np.argmin(np.linalg.norm(centers - np.asarray(mouse_position), axis=1))]
    return int(x), int(y)


def as_item_roi(crop_roi: list[int], left: int = 0) -> ItemRoi:
    x, y, w, h = crop_roi
    return x + left, y, w, h


class FilterOutcome(StrEnum):
    SKIPPED = "skipped"
    NO_MATCH = "no_match"
    MATCH = "match"
    CODEX_UPGRADE = "codex_upgrade"


@dataclass(frozen=True)
class FilterEvaluation:
    outcome: FilterOutcome
    filter_result: FilterResult
    matched_affixes: tuple[Affix, ...] = ()
    aspect_matched: bool = False


def classify_filter_outcome(filter_result: FilterResult) -> FilterEvaluation:
    if filter_result.skipped:
        return FilterEvaluation(FilterOutcome.SKIPPED, filter_result)

    matched_affixes = tuple(filter_result.matched[0].matched_affixes) if filter_result.matched else ()
    aspect_matched = any(matched.aspect_match for matched in filter_result.matched)
    if not filter_result.keep:
        outcome = FilterOutcome.NO_MATCH
    elif any(matched.profile.endswith(ASPECT_UPGRADES_LABEL) for matched in filter_result.matched):
        outcome = FilterOutcome.CODEX_UPGRADE
    else:
        outcome = FilterOutcome.MATCH
    return FilterEvaluation(outcome, filter_result, matched_affixes, aspect_matched)


@dataclass(frozen=True)
class RenderCommand:
    item: Item
    item_roi: ItemRoi
    evaluation: FilterEvaluation | None = None
    locator_result: LocatorResult | None = None
