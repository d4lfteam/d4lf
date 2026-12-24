import pytest

from src.tools import benchmark
from src.tools.benchmark import Case, Timings, cases, replay
from src.tools.replay.common import game_resolution


def test_every_tooltip_fixture_has_one_replay_case() -> None:
    names = sorted(case.name for case in cases())
    assert names
    assert names == sorted(path.stem for path in benchmark.DATA.glob("*.webp"))


@pytest.mark.parametrize("case", cases(), ids=lambda case: case.name)
def test_benchmark_replays_reference_geometry(case: Case) -> None:
    with game_resolution("3840x2160"):
        times = Timings()
        replay(case, case.frame(), times)
        assert set(times.report()) == {"detect", "confirm", "histogram", "markers"}


def test_live_benchmark_requests_fresh_frames_and_excludes_warmup(mocker) -> None:
    mocker.patch.object(benchmark, "start_detecting_window")
    mocker.patch.object(benchmark, "game_window_ready", return_value=True)
    mocker.patch.object(benchmark, "is_window_foreground")
    capture = mocker.patch.object(benchmark, "capture")
    with game_resolution("3840x2160"):
        timings = benchmark.live(2)
    assert set(timings.samples) == {"foreground", "full", "strip", "grid", "icon"}
    assert all(len(values) == 2 for values in timings.samples.values())
    assert capture.call_count == 12
    assert all(call.kwargs["force_new"] for call in capture.call_args_list)
    assert capture.call_args.kwargs["region"] == (2440, 1332, 126, 124)
