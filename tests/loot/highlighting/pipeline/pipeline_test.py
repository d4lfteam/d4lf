import numpy as np
import pytest

from src.item import FilterResult, MatchedFilter
from src.loot.highlighting.pipeline import FilterOutcome, as_item_roi, classify_filter_outcome, select_target_center


def test_select_target_center_uses_vendor_centers_for_shop_items() -> None:
    result = select_target_center(
        (98, 101), np.array([[0, 0], [50, 50]]), np.array([[100, 100], [200, 200]]), is_in_shop=True
    )

    assert result == (100, 100)


def test_as_item_roi_converts_crop_roi() -> None:
    assert as_item_roi([1, 2, 3, 4]) == (1, 2, 3, 4)


@pytest.mark.parametrize(
    ("filter_result", "expected_outcome"),
    [
        (FilterResult(False, [], skipped=True), FilterOutcome.SKIPPED),
        (FilterResult(False, [MatchedFilter("profile")]), FilterOutcome.NO_MATCH),
        (FilterResult(True, [MatchedFilter("profile")]), FilterOutcome.MATCH),
        (FilterResult(True, [MatchedFilter("profile.AspectUpgrades")]), FilterOutcome.CODEX_UPGRADE),
    ],
)
def test_classify_filter_outcome_distinguishes_rendering_paths(filter_result, expected_outcome) -> None:
    evaluation = classify_filter_outcome(filter_result)

    assert evaluation.outcome is expected_outcome
    assert evaluation.filter_result is filter_result
