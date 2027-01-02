import cv2
import numpy as np
import pytest

from src.automation import SlotGrid
from src.perception import tooltip
from src.perception.tooltip import (
    DescrDetection,
    Feature,
    confirmation_crop,
    find_descr_with_diagnostics,
    tooltip_region,
)
from src.settings import BASE_DIR
from src.tools.benchmark import cases
from src.tools.replay.common import game_resolution


def _make_match(center: tuple[int, int], name: str = "", region: list[int] | None = None) -> Feature:
    return Feature(center=center, name=name, region=region or [*center, 1, 1])


@pytest.mark.parametrize(
    ("resolution", "name", "slot", "top", "divider", "bottom"),
    [
        ("1280x720", "legendary", 47, 52, 187, 581),
        ("1920x1080", "rare", 13, 247, 394, 878),
        ("3840x2036", "distilled_fear", 16, 960, 1185, 1655),
        ("3840x2036", "stygian_stone", 33, 147, 373, 933),
    ],
)
def test_tooltip_ignores_stash_tabs_and_grid_lines(resolution, name, slot, top, divider, bottom):
    with game_resolution(resolution):
        anchor = SlotGrid.STASH.centers()[slot]
        height = resolution.split("x")[1]
        frame = cv2.imread(str(BASE_DIR / f"tests/assets/ui/tooltip_{name}_{height}p.webp"))
        assert frame is not None
        detection = find_descr_with_diagnostics(frame, anchor, tooltip_region(anchor)[0])
        assert detection.found
        assert detection.top_left_match is not None
        assert detection.separator_match is not None
        assert detection.bottom_match is not None
        assert detection.top_left_match.region[1] == pytest.approx(top, abs=2)
        assert detection.separator_match.center[1] == pytest.approx(divider, abs=1)
        assert detection.bottom_match.center[1] == pytest.approx(bottom, abs=3)


@pytest.mark.parametrize(
    ("resolution", "name", "slot"), [("1280x720", "empty_720p", 0), ("1920x1018", "grid_1018p", 2)]
)
def test_stash_without_tooltip(resolution, name, slot):
    with game_resolution(resolution):
        anchor = SlotGrid.STASH.centers()[slot]
        frame = cv2.imread(str(BASE_DIR / f"tests/assets/ui/tooltip_{name}.webp"))
        assert frame is not None
        assert not find_descr_with_diagnostics(frame, anchor, tooltip_region(anchor)[0]).found


@pytest.mark.parametrize("gamma", [0.6, 1.5])
@pytest.mark.parametrize("name", ["stash0", "stash11"])
def test_display_gamma_does_not_move_the_crop(name, gamma):
    with game_resolution("3840x2160"):
        case = next(case for case in cases() if case.name == name)
        levels = np.uint8(255 * (np.arange(256) / 255) ** gamma)
        frame = cv2.LUT(case.frame(), levels)
        assert find_descr_with_diagnostics(frame, case.anchor).crop_roi == pytest.approx(case.crop, abs=4)


@pytest.mark.parametrize("name", ["stash0", "stash11", "gear28", "pack39"])
def test_full_frame_and_strip_locate_the_same_tooltip(name):
    with game_resolution("3840x2160"):
        case = next(case for case in cases() if case.name == name)
        left, _, width, _ = tooltip_region(case.anchor)
        frame = case.frame()
        full = find_descr_with_diagnostics(frame, case.anchor)
        strip = find_descr_with_diagnostics(frame[:, left : left + width], case.anchor, left)
        assert full.crop_roi == pytest.approx(case.crop, abs=4)
        assert strip.cropped_descr is not None
        np.testing.assert_array_equal(full.cropped_descr, strip.cropped_descr)
        assert strip.separator_match is not None
        assert strip.separator_match.center[1] == case.separator[1] + case.crop[1]


def test_full_width_grid_line_cannot_replace_the_header_divider():
    with game_resolution("3840x2160"):
        case = cases()[0]
        frame = case.frame()
        y = case.crop[1] + case.separator[1]
        frame[y - 3 : y + 4, :, :] = 90
        assert not find_descr_with_diagnostics(frame, case.anchor).found


def test_confirmation_reads_new_pixels_and_redetects_changed_border(mocker) -> None:
    old = np.zeros((100, 100, 4), dtype=np.uint8)
    second = old.copy()
    second[30, 30] = 255
    detection = DescrDetection(
        True, old[20:80, 20:80], [20, 20, 60, 60], _make_match((10, 10)), _make_match((25, 25)), _make_match((90, 90))
    )
    detect = mocker.patch.object(tooltip, "find_descr_with_diagnostics", return_value=DescrDetection(False))
    result = confirmation_crop(old, second, (300, 200), detection, 100)
    assert result is not None
    assert np.shares_memory(result, second)
    detect.assert_not_called()
    second[90, 90] = 255
    assert confirmation_crop(old, second, (300, 200), detection, 100) is None
    detect.assert_called_once_with(second, (300, 200), left=100)


def test_divider_ranks_the_whole_band_after_the_first_qualifying_row():
    panel = np.zeros((32, 800, 4), dtype=np.uint8)[:, :720, 1]
    samples = panel[:, 96:288:24]
    samples[5] = 60
    samples[5, -1] = 2
    samples[12] = 40
    samples[13:15] = 80
    samples[13:15, 0] = 0
    samples[19] = 100
    panel.flags.writeable = False
    assert tooltip._divider(panel, 24) == (13, 70.0)


@pytest.mark.parametrize(("extra", "line"), [(3, 10), (4, 5)])
def test_divider_rounds_mean_contrast_before_testing_the_threshold(extra, line):
    panel = np.zeros((13, 300), dtype=np.uint8)
    panel[5, 40:120:10] = 15
    panel[5, 40] += extra
    panel[10, 40:120:10] = 25
    assert tooltip._divider(panel, 10) == (line, 15.5 if line == 5 else 25.0)
