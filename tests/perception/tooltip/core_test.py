from types import SimpleNamespace

import numpy as np
import pytest

from src.perception.matching.models import SearchResult, TemplateMatch
from src.perception.tooltip.core import (
    DescrDetection,
    _choose_best_match,
    _template_search,
    confirmation_crop,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
)
from src.settings import get_ui_coordinates
from src.tools.replay.common import game_resolution


def _make_match(
    center: tuple[int, int], score: float, name: str = "", region: list[int] | None = None
) -> TemplateMatch:
    resolved_region = region if region is not None else [center[0], center[1], 1, 1]
    return TemplateMatch(center=center, name=name, region=resolved_region, score=score)


def test_choose_best_match_selects_closest_match() -> None:
    closest_from_left_result = _make_match((90, 70), 0.99)
    closest_from_right_result = _make_match((125, 60), 0.70)

    result = _choose_best_match(
        SearchResult(matches=[closest_from_left_result, closest_from_right_result]), anchor_x=120
    )

    assert result == closest_from_right_result


def test_choose_best_match_does_not_filter_matches_by_screen_side() -> None:
    closest_from_left_result = _make_match((275, 70), 0.70)
    closest_from_right_result = _make_match((310, 60), 0.99)

    result = _choose_best_match(
        SearchResult(matches=[closest_from_left_result, closest_from_right_result]), anchor_x=300
    )

    assert result == closest_from_right_result


def test_choose_best_match_returns_no_match_for_unsuccessful_search() -> None:
    result = _choose_best_match(SearchResult(), anchor_x=120)

    assert result is None


def test_choose_best_match_uses_score_to_break_distance_tie() -> None:
    lower_score = _make_match((110, 70), 0.70)
    higher_score = _make_match((130, 60), 0.90)

    result = _choose_best_match(SearchResult(matches=[lower_score, higher_score]), anchor_x=120)

    assert result == higher_score


def test_find_descr_searches_right_roi_for_left_half_anchor(mocker) -> None:
    resources = SimpleNamespace(
        offsets=SimpleNamespace(item_descr_width=100, item_descr_pad=10),
        pos=SimpleNamespace(window_dimensions=(400, 200)),
        roi=SimpleNamespace(
            rel_descr_search_left=np.array([-10, 0, 10, 10]), rel_descr_search_right=np.array([10, 0, 10, 10])
        ),
    )
    mocker.patch("src.perception.tooltip.core.get_ui_coordinates", return_value=resources)
    template_search = mocker.patch("src.perception.tooltip.core._template_search", return_value=SearchResult())

    detection = find_descr_with_diagnostics(np.zeros((20, 20, 3), dtype=np.uint8), (100, 0))

    assert detection.failure_reason == "missing_top_left_border"
    template_search.assert_called_once_with(mocker.ANY, 100, resources.roi.rel_descr_search_right)


def test_find_descr_searches_left_roi_for_right_half_anchor(mocker) -> None:
    resources = SimpleNamespace(
        offsets=SimpleNamespace(item_descr_width=100, item_descr_pad=10),
        pos=SimpleNamespace(window_dimensions=(400, 200)),
        roi=SimpleNamespace(
            rel_descr_search_left=np.array([-10, 0, 10, 10]), rel_descr_search_right=np.array([10, 0, 10, 10])
        ),
    )
    mocker.patch("src.perception.tooltip.core.get_ui_coordinates", return_value=resources)
    template_search = mocker.patch("src.perception.tooltip.core._template_search", return_value=SearchResult())

    detection = find_descr_with_diagnostics(np.zeros((20, 20, 3), dtype=np.uint8), (300, 0))

    assert detection.failure_reason == "missing_top_left_border"
    template_search.assert_called_once_with(mocker.ANY, 300, resources.roi.rel_descr_search_left)


def test_get_separator_match_in_crop_translates_full_image_coordinates() -> None:
    detection = DescrDetection(
        found=True,
        cropped_descr=np.zeros((100, 100, 3), dtype=np.uint8),
        crop_roi=[90, 200, 100, 100],
        separator_match=_make_match((110, 220), 0.9, name="item_seperator_short_rare", region=[100, 210, 20, 10]),
    )

    result = get_separator_match_in_crop(detection)

    assert result is not detection.separator_match
    assert result is not None
    separator_match = detection.separator_match
    assert separator_match is not None
    assert result.center == (20, 20)
    assert result.region == [10, 10, 20, 10]
    assert result.name == separator_match.name
    assert result.score == separator_match.score


def test_find_descr_clips_crop_to_image_before_translating_separator(mocker) -> None:
    mocker.patch(
        "src.perception.tooltip.core.get_ui_coordinates",
        return_value=SimpleNamespace(
            offsets=SimpleNamespace(item_descr_width=100, item_descr_pad=10, item_descr_off_bottom_edge=0),
            pos=SimpleNamespace(window_dimensions=(100, 100)),
            roi=SimpleNamespace(rel_descr_search_left=[0, 0, 1, 1], rel_descr_search_right=[0, 0, 1, 1]),
        ),
    )
    top_left_match = _make_match((80, 10), 0.9, name="item_top_left_legendary", region=[70, 0, 20, 20])
    separator_match = _make_match((85, 30), 0.9, name="separator", region=[80, 25, 10, 10])
    mocker.patch("src.perception.tooltip.core._template_search", return_value=SearchResult(matches=[top_left_match]))
    mocker.patch("src.perception.tooltip.core.find_seperator_short", return_value=separator_match)
    mocker.patch("src.perception.tooltip.core.search", return_value=SearchResult())

    detection = find_descr_with_diagnostics(np.zeros((100, 100, 3), dtype=np.uint8), (0, 0))

    assert detection.crop_roi == [80, 10, 20, 90]
    assert detection.cropped_descr is not None
    assert detection.cropped_descr.shape[:2] == (90, 20)
    translated_match = get_separator_match_in_crop(detection)
    assert translated_match is not None
    assert translated_match.center == (5, 20)


def test_confirmation_reads_new_pixels_and_redetects_changed_border(mocker) -> None:
    old = np.zeros((100, 100, 4), dtype=np.uint8)
    second = old.copy()
    second[30, 30] = 255
    detection = DescrDetection(
        True,
        old[20:80, 20:80],
        [20, 20, 60, 60],
        _make_match((10, 10), 1),
        _make_match((25, 25), 1),
        _make_match((90, 90), 1),
    )
    detect = mocker.patch("src.perception.tooltip.core.find_descr_with_diagnostics", return_value=DescrDetection(False))
    result = confirmation_crop(old, second, (300, 200), detection, 100)
    assert result is not None
    assert np.shares_memory(result, second)
    detect.assert_not_called()
    second[90, 90] = 255
    assert confirmation_crop(old, second, (300, 200), detection, 100) is None
    detect.assert_called_once_with(second, (300, 200), left=100)


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("resolution", ["1920x1080", "2560x1440", "3840x2160"])
def test_corner_search_includes_last_origin_but_excludes_padding(side, resolution):
    with game_resolution(resolution):
        ui = get_ui_coordinates()
        roi = getattr(ui.roi, f"rel_descr_search_{side}")
        pixels = ui.templates["item_top_left_magic_1080p_special"].img_bgr
        assert pixels is not None
        height, width = pixels.shape[:2]
        frame = np.zeros((roi[3] + height, roi[2] + width, 3), np.uint8)
        x, y = roi[2] - 1, roi[3] - 1
        frame[y : y + height, x : x + width] = pixels
        matches = _template_search(frame, -int(roi[0]), roi).matches
        assert any(match.region == [x, y, width, height] for match in matches)
        frame.fill(0)
        frame[y : y + height, x + 1 : x + 1 + width] = pixels
        assert not _template_search(frame, -int(roi[0]), roi).success
