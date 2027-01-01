import pytest

from src.perception import update_window_position
from src.perception.capture.core import CAMERA, NO_WINDOW
from src.tools import benchmark
from src.tools.benchmark import Case, Timings, cases, replay
from src.tools.replay.common import game_resolution


def test_stash_replay_checks_occupied_slots_and_discards_warmup():
    times = Timings()
    benchmark.replay_stash(2, times)
    assert set(times.samples) == {
        "stash_grid_2160p",
        "stash_tab_2160p",
        "stash_partial",
        "stash_unchanged",
        "stash_emptied",
        "stash_capacity",
    }
    assert all(len(values) == 2 for values in times.samples.values())


def test_every_tooltip_fixture_has_one_replay_case() -> None:
    names = sorted(case.name for case in cases())
    assert names
    assert names == sorted(path.stem for path in benchmark.DATA.glob("*.webp"))


@pytest.mark.parametrize("case", cases(), ids=lambda case: case.name)
def test_benchmark_replays_reference_geometry(case: Case) -> None:
    with game_resolution("3840x2160"):
        times = Timings()
        replay(case, case.frame(), times)
        assert set(times.report()) == {"detect", "confirm", "histogram", "markers", "tooltip_unchanged"}


def test_live_benchmark_requests_fresh_frames_and_excludes_warmup(mocker) -> None:
    mocker.patch.object(benchmark, "start_detecting_window")
    mocker.patch.object(benchmark, "game_window_ready", return_value=True)
    mocker.patch.object(benchmark, "is_window_foreground", return_value=True)
    mocker.patch.object(benchmark, "sleep")
    capture = mocker.patch.object(benchmark, "capture")
    with game_resolution("3840x2160"):
        timings = benchmark.live(2)
    assert len(timings.samples["foreground"]) == 8
    for name in ("full", "strip", "grid", "icon"):
        assert len(timings.samples[name]) == 2
        assert len(timings.samples[f"{name}_cpu_mean"]) == 1
    assert capture.call_count == 13
    assert all(call.kwargs["force_new"] for call in capture.call_args_list)
    assert capture.call_args.kwargs["region"] == (2440, 1332, 126, 124)


def test_live_startup_waits_for_1080p_coordinates(mocker, monkeypatch) -> None:
    mocker.patch.object(CAMERA, "window_roi", NO_WINDOW)
    mocker.patch.object(
        benchmark, "start_detecting_window", side_effect=lambda _: update_window_position(0, 0, 1920, 1080)
    )
    mocker.patch.object(benchmark, "is_window_foreground", return_value=True)
    mocker.patch.object(benchmark, "sleep")
    capture = mocker.patch.object(benchmark, "capture")
    with game_resolution("3840x2160"):
        ui = benchmark.get_ui_coordinates()
        scale = ui.set_resolution

        def check_readiness(resolution: tuple[int, int]) -> None:
            assert not benchmark.game_window_ready()
            scale(resolution)

        with monkeypatch.context() as patch:
            patch.setattr(ui, "set_resolution", check_readiness)
            benchmark.live(1)

    assert [call.kwargs.get("region") for call in capture.call_args_list] == [
        None,
        None,
        None,
        (825, 0, 487, 1080),
        (825, 0, 487, 1080),
        (1268, 722, 607, 243),
        (1268, 722, 607, 243),
        (1220, 666, 63, 62),
        (1220, 666, 63, 62),
    ]


def test_inventory_replay_checks_all_resolutions_and_markings():
    times = Timings()
    benchmark.replay_inventory(1, times)
    assert len(times.samples["inventory_markings"]) == 2
    for resolution in ("1280x720", "1920x1080", "2560x1440", "3440x1440", "5120x1440", "3840x2160"):
        assert len(times.samples[f"inventory_open_{resolution}"]) == 1


def test_live_benchmark_rejects_focus_loss(mocker):
    mocker.patch.object(benchmark, "start_detecting_window")
    mocker.patch.object(benchmark, "game_window_ready", return_value=True)
    mocker.patch.object(benchmark, "is_window_foreground", side_effect=[True, False])
    mocker.patch.object(benchmark, "sleep")
    mocker.patch.object(benchmark, "capture")
    with game_resolution("3840x2160"), pytest.raises(RuntimeError, match="foreground"):
        benchmark.live(1)
