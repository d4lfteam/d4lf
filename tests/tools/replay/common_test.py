import cv2
import numpy as np
import pytest

from src.tools.replay import common
from src.tools.replay.common import (
    ReplayConfigurationError,
    Timings,
    font_scale,
    game_resolution,
    load_replay_image,
    raise_configuration_error,
    run_replay_main,
    save_replay_output,
    write_image,
)


def test_timings_discard_the_warmup_round_and_pass_arguments_through() -> None:
    times = Timings()
    results = [sample.measure("divide", divmod, value, 2) for value, sample in enumerate(times.rounds(2))]

    assert results == [(0, 0), (0, 1), (1, 0)]
    assert len(times.samples["divide"]) == 2
    assert set(times.report()) == {"divide"}


def test_font_scale_grows_with_the_image_height() -> None:
    assert font_scale(np.zeros((400, 800, 3))) < font_scale(np.zeros((800, 1600, 3)))


@pytest.mark.parametrize("resolution", ["3840", "0x1080", "1920x1080x1"])
def test_game_resolution_rejects_malformed_values(resolution) -> None:
    with pytest.raises(ReplayConfigurationError, match="WIDTHxHEIGHT"), game_resolution(resolution):
        pytest.fail("entered with an invalid resolution")


def test_load_replay_image_rejects_missing_and_corrupt_files(tmp_path) -> None:
    corrupt = tmp_path / "corrupt.png"
    corrupt.write_text("not an image", encoding="utf-8")
    for path in (tmp_path / "missing.png", corrupt):
        with pytest.raises(ReplayConfigurationError, match="Screen cannot be read"):
            load_replay_image(path, label="Screen")


def test_write_image_reports_a_failed_write(tmp_path) -> None:
    with pytest.raises(OSError, match="Could not write replay output"):
        write_image(tmp_path / "missing" / "out.png", np.zeros((4, 4, 3), dtype=np.uint8))


@pytest.mark.parametrize("display", [True, False])
def test_save_replay_output_only_blocks_on_a_window_when_displaying(tmp_path, monkeypatch, display) -> None:
    calls = []
    monkeypatch.setattr(cv2, "imshow", lambda *args: calls.append(("show", args[0])))
    monkeypatch.setattr(cv2, "waitKey", lambda *_args: calls.append(("wait", None)))
    monkeypatch.setattr(cv2, "destroyWindow", lambda *args: calls.append(("destroy", args[0])))
    path = tmp_path / "out.png"

    save_replay_output(path, np.zeros((4, 4, 3), dtype=np.uint8), window_name="title", display=display)

    assert path.is_file()
    assert calls == ([("show", "title"), ("wait", None), ("destroy", "title")] if display else [])


@pytest.mark.parametrize(
    ("replay", "expected"), [(lambda: True, 0), (lambda: False, 1), (lambda: raise_configuration_error("bad"), 2)]
)
def test_run_replay_main_maps_outcome_to_exit_status(monkeypatch, replay, expected) -> None:
    monkeypatch.setattr(common, "setup", lambda **_kwargs: None)

    assert run_replay_main(replay) == expected
