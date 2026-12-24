from threading import Event
from time import sleep
from typing import TYPE_CHECKING

import cv2
import numpy as np
import pytest

import src.perception.matching.engine as matching
from src.perception.matching import SearchConfig
from src.perception.matching.models import ImageMatch
from src.settings import Template

if TYPE_CHECKING:
    from src.perception.matching.config import SearchMode


def _read_test_image(name: str) -> np.ndarray:
    image = cv2.imread(f"tests/assets/template_finder/{name}")
    if image is None:
        message = f"Missing test image: {name}"
        raise AssertionError(message)
    return image


def test_search() -> None:
    image = _read_test_image("stash_slots.png")
    slash = _read_test_image("stash_slot_slash.png")
    cross = _read_test_image("stash_slot_cross.png")
    threshold = 0.6
    result = matching.search([cross, slash], image, SearchConfig(threshold=threshold))
    match = result.matches[0]
    assert threshold <= match.score <= 1


def test_search_best_match() -> None:
    image = _read_test_image("stash_slots.png")
    slash = _read_test_image("stash_slot_slash.png")
    cross = _read_test_image("stash_slot_cross.png")
    result = matching.search([cross, slash], image, SearchConfig(threshold=0.6, mode="all"))
    match = result.matches[0]
    assert match.center is not None
    x, y = match.center
    assert 38 < x < 76
    assert 0 < y < 38


def test_search_all() -> None:
    image = _read_test_image("stash_slots.png")
    empty = _read_test_image("stash_slot_empty.png")
    result = matching.search(empty, image, SearchConfig(threshold=0.98, mode="all"))
    matches = result.matches
    assert len(matches) == 3


def test_search_all_multiple_templates() -> None:
    image = _read_test_image("stash_slots.png")
    empty = _read_test_image("stash_slot_empty.png")
    slash = _read_test_image("stash_slot_slash.png")
    result = matching.search([empty, slash], image, SearchConfig(threshold=0.98, mode="all"))
    matches = result.matches
    assert len(matches) == 4


def test_search_all_stops_when_condition_is_met() -> None:
    image = _read_test_image("stash_slots.png")
    empty = _read_test_image("stash_slot_empty.png")

    config = SearchConfig(
        threshold=0.98, mode="all", use_parallel=False, stop_condition=lambda matches: len(matches) >= 2
    )
    result = matching.search(empty, image, config)

    assert len(result.matches) == 2


def test_sequential_first_search_skips_templates_after_match(mocker) -> None:
    templates = [Template(name=name) for name in ("absent", "matched", "unused")]
    mocker.patch.object(matching, "process_template_refs", return_value=templates)
    find_matches = mocker.patch(
        "src.perception.matching.executor.find_image_matches", side_effect=[[], [ImageMatch((0, 0, 4, 4), 0.9)]]
    )

    result = matching.search(["absent", "matched", "unused"], np.zeros((10, 10, 3)), SearchConfig(use_parallel=False))

    assert [match.name for match in result.matches] == ["matched"]
    assert [call.args[0].name for call in find_matches.call_args_list] == ["absent", "matched"]


@pytest.mark.parametrize("mode", ["all", "first"])
def test_parallel_stop_condition_preserves_template_order(mocker, mode: SearchMode) -> None:
    correct_template = Template(name="correct")
    false_template = Template(name="false")
    fast_template_finished = Event()

    mocker.patch(
        "src.perception.matching.engine.process_template_refs", return_value=[correct_template, false_template]
    )

    def fake_get_cv_result(template, *_args, **_kwargs):
        if template.name == "correct":
            assert fast_template_finished.wait(timeout=1)
            sleep(0.05)
        else:
            fast_template_finished.set()
        return np.array([[0.9]], dtype=np.float32), np.zeros((1, 1), dtype=np.uint8), [0, 0, 4, 4]

    mocker.patch("src.perception.matching.matcher.get_cv_result", side_effect=fake_get_cv_result)

    result = matching.search(
        ["correct", "false"],
        np.zeros((10, 10, 3), dtype=np.uint8),
        SearchConfig(threshold=0.8, mode=mode, stop_condition=lambda matches: len(matches) >= 1),
    )

    assert [match.name for match in result.matches] == ["correct"]


def test_process_template_refs_preserves_transparent_template_mask() -> None:
    image = np.full((4, 4, 4), 255, dtype=np.uint8)
    image[0, 0, 3] = 0

    template = matching.process_template_refs(image)[0]

    assert isinstance(template.alpha_mask, np.ndarray)
    assert template.alpha_mask[0, 0] == 0
    assert template.alpha_mask[1, 1] == 255


def test_first_search_stops_after_one_peak(mocker) -> None:
    peaks = mocker.spy(cv2, "minMaxLoc")
    image = _read_test_image("stash_slots.png")
    empty = _read_test_image("stash_slot_empty.png")
    result = matching.search(empty, image, SearchConfig(threshold=0.98))
    assert len(result.matches) == 1
    assert peaks.call_count == 1


def test_multi_template_grayscale_search_converts_roi_once(mocker) -> None:
    image = _read_test_image("stash_slots.png")
    empty = _read_test_image("stash_slot_empty.png")
    slash = _read_test_image("stash_slot_slash.png")
    roi = [1, 2, image.shape[1] - 1, image.shape[0] - 2]
    config = SearchConfig(roi=roi, use_grayscale=True, mode="all", threshold=0.8)
    expected = [match.region for img in (empty, slash) for match in matching.search(img, image, config).matches]
    templates = [Template.from_image(img) for img in (empty, slash)]
    mocker.patch.object(matching, "process_template_refs", return_value=templates)
    conversions = mocker.spy(cv2, "cvtColor")
    result = matching.search(["empty", "slash"], image, config)
    assert sorted(match.region for match in result.matches) == sorted(expected)
    assert conversions.call_count == 1
    assert conversions.call_args.args[0].shape == (roi[3], roi[2], 3)


def test_parallel_stop_condition_limits_pending_searches(mocker) -> None:
    names = [str(index) for index in range(35)]
    templates = [Template(name=name) for name in names]
    mocker.patch.object(matching, "process_template_refs", return_value=templates)
    find = mocker.patch(
        "src.perception.matching.executor.find_image_matches", return_value=[ImageMatch((0, 0, 4, 4), 0.9)]
    )
    config = SearchConfig(mode="all", stop_condition=bool)
    result = matching.search(names, np.zeros((10, 10, 3), dtype=np.uint8), config)
    assert [match.name for match in result.matches] == ["0"]
    assert find.call_count < len(templates)
