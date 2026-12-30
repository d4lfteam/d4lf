from threading import Event
from time import sleep
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.perception import matching
from src.perception.matching import SearchConfig, TemplateMatch, find_template, search
from src.settings import Template

ASSETS = "tests/assets/template_finder"
FOUND = [TemplateMatch((2, 2), "match", [0, 0, 4, 4], 0.9)]


def _read(name: str) -> np.ndarray:
    image = cv2.imread(f"{ASSETS}/{name}.png")
    assert image is not None
    return image


@pytest.fixture
def slots() -> np.ndarray:
    return _read("stash_slots")


@pytest.fixture(autouse=True)
def templates(mocker) -> dict[str, Template]:
    catalog = {name: Template.from_image(_read(f"stash_slot_{name}"), name) for name in ("empty", "slash", "cross")}
    mocker.patch.object(matching, "get_ui_coordinates", return_value=SimpleNamespace(templates=catalog))
    return catalog


def test_search_defaults_to_one_match_from_any_template(slots) -> None:
    (match,) = search(["cross", "slash"], slots, SearchConfig(threshold=0.6)).matches
    assert 0.6 <= match.score <= 1


def test_search_all_puts_best_match_first(slots) -> None:
    x, y = search(["cross", "slash"], slots, SearchConfig(threshold=0.6, mode="all")).matches[0].center
    assert 38 < x < 76
    assert 0 < y < 38


@pytest.mark.parametrize(("refs", "count"), [("empty", 3), (["empty", "slash"], 4)])
def test_search_all_finds_every_match(slots, refs, count) -> None:
    assert len(search(refs, slots, SearchConfig(threshold=0.98, mode="all")).matches) == count


def test_unknown_template_is_reported_and_skipped(slots, caplog) -> None:
    assert not search("missing", slots, SearchConfig()).success
    assert "Template not defined: missing" in caplog.text


def test_search_all_stops_when_condition_is_met(slots) -> None:
    config = SearchConfig(
        threshold=0.98, mode="all", use_parallel=False, stop_condition=lambda matches: len(matches) >= 2
    )
    assert len(search("empty", slots, config).matches) == 2


def test_sequential_first_search_skips_templates_after_match(slots, mocker) -> None:
    find = mocker.patch.object(matching, "find_template", side_effect=[[], FOUND])

    assert search(["empty", "slash", "cross"], slots, SearchConfig(use_parallel=False)).matches == FOUND
    assert [call.args[0].name for call in find.call_args_list] == ["empty", "slash"]


@pytest.mark.parametrize("mode", ["all", "first"])
def test_parallel_stop_condition_preserves_template_order(slots, mocker, mode) -> None:
    fast_template_finished = Event()

    def find(template, *_args):
        if template.name == "slash":
            assert fast_template_finished.wait(timeout=1)
            sleep(0.05)
        else:
            fast_template_finished.set()
        return [TemplateMatch((2, 2), template.name, [0, 0, 4, 4], 0.9)]

    mocker.patch.object(matching, "find_template", side_effect=find)
    result = search(["slash", "cross"], slots, SearchConfig(mode=mode, stop_condition=bool))

    assert [match.name for match in result.matches] == ["slash"]


def test_parallel_stop_condition_limits_pending_searches(slots, mocker) -> None:
    find = mocker.patch.object(matching, "find_template", return_value=FOUND)

    assert search(["empty"] * 35, slots, SearchConfig(mode="all", stop_condition=bool)).matches == FOUND
    assert find.call_count < 35


def test_first_parallel_result_does_not_wait_for_a_slower_worker(slots, mocker) -> None:
    slow_started, release_slow, slow_finished = Event(), Event(), Event()

    def find(template, *_args):
        if template.name == "slash":
            slow_started.set()
            release_slow.wait(timeout=2)
            slow_finished.set()
            return []
        assert slow_started.wait(timeout=1)
        return FOUND

    mocker.patch.object(matching, "find_template", side_effect=find)
    try:
        assert search(["slash", "cross"], slots, SearchConfig()).matches == FOUND
        assert not slow_finished.is_set()
    finally:
        release_slow.set()


def test_first_search_stops_after_one_peak(slots, mocker) -> None:
    peaks = mocker.spy(cv2, "minMaxLoc")
    assert len(search("empty", slots, SearchConfig(threshold=0.98)).matches) == 1
    assert peaks.call_count == 1


def test_multi_template_grayscale_search_converts_roi_once(slots, mocker) -> None:
    roi = [1, 2, slots.shape[1] - 1, slots.shape[0] - 2]
    config = SearchConfig(roi=roi, use_grayscale=True, mode="all", threshold=0.8)
    expected = [match.region for name in ("empty", "slash") for match in search(name, slots, config).matches]
    conversions = mocker.spy(cv2, "cvtColor")

    result = search(["empty", "slash"], slots, config)

    assert sorted(match.region for match in result.matches) == sorted(expected)
    assert conversions.call_count == 1
    assert conversions.call_args.args[0].shape == (roi[3], roi[2], 3)


def test_captured_bgra_frames_match_like_bgr_images(slots) -> None:
    config = SearchConfig(threshold=0.98, mode="all")
    captured = cv2.cvtColor(slots, cv2.COLOR_BGR2BGRA)
    assert search("empty", captured, config) == search("empty", slots, config)


def test_match_region_is_relative_to_the_searched_image() -> None:
    pixels = np.arange(10, 130, 10, dtype=np.uint8).reshape(2, 2, 3)
    image = np.zeros((10, 12, 3), dtype=np.uint8)
    image[4:6, 5:7] = pixels

    (match,) = find_template(Template(name="marker", img_bgr=pixels), image, SearchConfig(0.99), (100, 200))

    assert match.region == [105, 204, 2, 2]
    assert match.center == (106, 205)
    assert match.score == pytest.approx(1.0)


def test_masked_search_clears_undefined_scores() -> None:
    template = Template.from_image(np.zeros((3, 3, 4), dtype=np.uint8))
    image = np.zeros((6, 6, 3), dtype=np.uint8)
    assert find_template(template, image, SearchConfig(threshold=0.01)) == []
