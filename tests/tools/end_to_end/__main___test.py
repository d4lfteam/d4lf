import json
import sys
from dataclasses import asdict

import pytest

if sys.platform != "win32":
    pytest.skip("The end-to-end benchmark requires Windows", allow_module_level=True)

from src.tools.end_to_end import __main__ as end_to_end
from src.tools.end_to_end.__main__ import Benchmark, count, nearest_rank
from src.tools.end_to_end.app import Usage


@pytest.fixture
def game(mocker):
    game = mocker.patch.object(end_to_end, "Game").return_value
    game.open_tab.return_value = {(0, 0): "junk", (1, 0): "unmarked"}
    game.marks.return_value = {(5, 5): "favorite"}
    return game


@pytest.mark.parametrize("mark", ["unmarked", "junk"])
def test_benchmark_rejects_carried_gear_before_touching_the_stash(game, mark):
    game.marks.return_value = {(5, 5): "favorite", (6, 5): mark}
    with pytest.raises(RuntimeError, match="only favorites"):
        Benchmark([1, 2], 2, 1)
    game.open_tab.assert_not_called()


@pytest.mark.parametrize("seen", ["match", "no match"])
def test_fast_vision_is_skipped_without_both_kinds_of_items(game, mocker, seen):
    benchmark = Benchmark([1], 1, 1)
    benchmark.feedback = {(0, 0): seen, (1, 0): seen}
    benchmark.fast(mocker.Mock())
    game.move.assert_not_called()


@pytest.mark.usefixtures("game")
def test_report_can_be_written_as_json():
    benchmark = Benchmark([1], 1, 1)
    benchmark.times["filter"] += [1.0, 3.0]
    benchmark.usage["filter"].append(Usage(1, 2, 3, 4))
    report = json.loads(json.dumps(benchmark.report(), default=asdict))
    assert report["times"]["filter"]["median"] == 2
    assert report["usage"]["filter"] == [{"seconds": 1, "cpu_ms": 2, "peak_rss_mib": 3, "peak_private_mib": 4}]


def test_p95_uses_the_nearest_rank():
    assert nearest_rank([float(value) for value in range(20, 0, -1)], 95) == 19
    assert nearest_rank([3.0], 95) == 3


def test_count_groups_marks():
    assert count({(0, 0): "junk", (1, 0): "unmarked", (2, 0): "junk"}) == {"junk": 2, "unmarked": 1}


def test_fast_exit_times_empty_space_separately_from_another_item(game, mocker):
    benchmark = Benchmark([1], 1, 1)
    mocker.patch.object(end_to_end, "pause")
    mocker.patch.object(end_to_end, "text_shown", return_value=None)
    mocker.patch.object(end_to_end, "wait_for", side_effect=[(20, "match"), (25, None)])

    benchmark.fast_slot((0, 0), None, record=True)

    game.move.assert_called_once_with((0, 0))
    game.leave.assert_called_once_with()
    assert benchmark.times["pointer exit to Fast Vision text cleared"] == [25]
