from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.automation import SlotGrid
from src.game_data import ItemRarity
from src.perception import tooltip
from src.perception.matching import SearchResult, TemplateMatch
from src.perception.tooltip import (
    DescrDetection,
    _choose_best_match,
    confirmation_crop,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    tooltip_region,
)
from src.settings import BASE_DIR, get_ui_coordinates
from src.tools.benchmark import cases
from src.tools.replay.common import game_resolution


def _make_match(
    center: tuple[int, int], score: float = 0.9, name: str = "", region: list[int] | None = None
) -> TemplateMatch:
    return TemplateMatch(center=center, name=name, region=region or [*center, 1, 1], score=score)


@pytest.mark.parametrize("rarity", [ItemRarity.Magic, ItemRarity.Legendary], ids=["matching family", "fallback"])
def test_vendor_search_includes_full_magic_corner_at_1080p(rarity, mocker):
    with game_resolution("1920x1080"):
        anchor = SlotGrid.VENDOR.centers()[2]
        left, _, width, height = tooltip_region(anchor)
        frame = np.zeros((height, width, 4), np.uint8)
        name = "item_top_left_magic_1080p_special"
        pixels = get_ui_coordinates().templates[name].img_bgr
        assert pixels is not None
        h, w = pixels.shape[:2]
        # The weapons vendor's third offer placed the corner here in a 1080p capture.
        x, y = 667 - left, 174
        frame[y : y + h, x : x + w, :3] = pixels
        search = mocker.spy(tooltip, "search")
        corner = find_descr_with_diagnostics(frame, anchor, left, rarity).top_left_match
        assert search.call_args_list[0].args[0] == tooltip.CORNERS_BY_RARITY[rarity]
        assert corner is not None
        assert corner.name == name
        assert corner.region == [x, y, w, h]


@pytest.mark.parametrize(
    ("name", "slot", "top", "bottom"),
    [("distilled_fear", 16, 960, 1647), ("stygian_stone", 33, 147, 925)],
    ids=["corner lookalike in the stash tabs", "bottom edge lookalike in the stash frame"],
)
@pytest.mark.parametrize("quick", [True, False])
def test_short_material_tooltip_ignores_stash_edges(name, slot, top, bottom, quick, mocker):
    with game_resolution("3840x2036"):
        anchor = SlotGrid.STASH.centers()[slot]
        frame = cv2.imread(str(BASE_DIR / f"tests/assets/ui/tooltip_{name}_2036p.webp"))
        assert frame is not None
        if not quick:
            mocker.patch.object(tooltip, "find_header_line", return_value=None)
        detection = find_descr_with_diagnostics(frame, anchor, tooltip_region(anchor)[0], quick=quick)
        assert detection.top_left_match is not None
        assert detection.bottom_match is not None
        assert detection.top_left_match.region[1] == pytest.approx(top, abs=2)
        assert detection.bottom_match.region[1] == pytest.approx(bottom, abs=2)


@pytest.mark.parametrize("name", ["stash0", "gear28", "pack39"])
def test_quick_search_finds_tooltips_in_every_grid(name):
    with game_resolution("3840x2160"):
        case = next(case for case in cases() if case.name == name)
        left, _, width, _ = tooltip_region(case.anchor)
        detection = find_descr_with_diagnostics(case.frame()[:, left : left + width], case.anchor, left, quick=True)
        assert detection.crop_roi == [case.crop[0] - left, *case.crop[1:]]


@pytest.mark.parametrize(
    ("name", "rarity", "corner", "region"),
    [
        ("stash11", None, "common", [61, 335, 44, 44]),
        ("stash11", ItemRarity.Magic, "magic", [67, 338, 34, 34]),
        ("pack39", None, "rare", [81, 157, 34, 34]),
    ],
    ids=["closest to a slot on the left", "rarity before distance", "closest to a slot on the right"],
)
def test_quick_search_chooses_between_overlapping_corners(name, rarity, corner, region):
    with game_resolution("3840x2160"):
        case = next(case for case in cases() if case.name == name)
        left, _, width, _ = tooltip_region(case.anchor)
        strip = case.frame()[:, left : left + width]
        match = find_descr_with_diagnostics(strip, case.anchor, left, rarity, quick=True).top_left_match
        assert match is not None
        assert match.name == f"item_top_left_{corner}"
        assert match.region == region


@pytest.mark.parametrize(
    ("candidates", "anchor_x", "expected"),
    [
        ([_make_match((90, 70), 0.99), _make_match((125, 60), 0.70)], 120, 1),
        ([_make_match((275, 70), 0.99), _make_match((310, 60), 0.70)], 300, 1),
        ([_make_match((110, 70), 0.70), _make_match((130, 60), 0.90)], 120, 1),
    ],
    ids=["closest", "closest despite lower score", "score breaks a distance tie"],
)
def test_choose_best_match(candidates, anchor_x, expected) -> None:
    assert _choose_best_match(candidates, anchor_x) is candidates[expected]


@pytest.mark.parametrize(("anchor_x", "searched"), [(100, (110, 0, 10, 10)), (300, (290, 0, 10, 10))])
def test_find_descr_searches_the_side_with_more_room(mocker, anchor_x, searched) -> None:
    resources = SimpleNamespace(
        offsets=SimpleNamespace(item_descr_width=100, item_descr_pad=10),
        pos=SimpleNamespace(window_dimensions=(400, 200)),
        roi=SimpleNamespace(
            rel_descr_search_left=np.array([-10, 0, 10, 10]), rel_descr_search_right=np.array([10, 0, 10, 10])
        ),
    )
    mocker.patch.object(tooltip, "get_ui_coordinates", return_value=resources)
    search = mocker.patch.object(tooltip, "search", return_value=SearchResult())

    detection = find_descr_with_diagnostics(np.zeros((20, 20, 3), dtype=np.uint8), (anchor_x, 0))

    assert detection.failure_reason == "missing_top_left_border"
    assert search.call_args.args[2].roi == searched


def test_find_descr_clips_crop_to_image_before_translating_separator(mocker) -> None:
    mocker.patch.object(
        tooltip,
        "get_ui_coordinates",
        return_value=SimpleNamespace(
            offsets=SimpleNamespace(item_descr_width=100, item_descr_pad=10, item_descr_off_bottom_edge=0),
            pos=SimpleNamespace(window_dimensions=(100, 100)),
            roi=SimpleNamespace(rel_descr_search_left=[0, 0, 1, 1], rel_descr_search_right=[0, 0, 1, 1]),
        ),
    )
    mocker.patch.object(tooltip, "_find_top_left", return_value=_make_match((80, 10), region=[70, 0, 20, 20]))
    separator = _make_match((85, 30), name="separator", region=[80, 25, 10, 10])
    mocker.patch.object(tooltip, "find_edge", side_effect=[separator, None, None])

    detection = find_descr_with_diagnostics(np.zeros((100, 100, 3), dtype=np.uint8), (0, 0))

    assert detection.crop_roi == [80, 10, 20, 90]
    assert detection.cropped_descr is not None
    assert detection.cropped_descr.shape[:2] == (90, 20)
    assert get_separator_match_in_crop(detection) == _make_match((5, 20), name="separator", region=[0, 15, 10, 10])
    assert detection.separator_match == _make_match((85, 30), name="separator", region=[80, 25, 10, 10])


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
    assert confirmation_crop(old, second, (300, 200), detection, 100, ItemRarity.Rare) is None
    detect.assert_called_once_with(second, (300, 200), left=100, rarity=ItemRarity.Rare)


@pytest.mark.parametrize("resolution", ["1920x1080", "2560x1440", "3840x2160"])
@pytest.mark.parametrize("fallback", [True, False])
def test_bottom_edge_returns_full_resolution_region(resolution, fallback, mocker):
    with game_resolution(resolution):
        ref = "item_bottom_edge"
        pixels = get_ui_coordinates().templates[ref].img_bgr
        assert pixels is not None
        height, width = pixels.shape[:2]
        frame = np.zeros((height + 64, width + 80, 4), np.uint8)
        frame[27 : 27 + height, 31 : 31 + width, :3] = pixels
        if fallback:
            mocker.patch.object(tooltip, "_refine", return_value=(-1.0, 0, 0))
        match = tooltip.find_edge(frame, [ref], (10, 8, width + 60, height + 48), 0.9, candidates=1)
        assert match is not None
        assert match.region == [31, 27, width, height]
        blank = np.zeros_like(frame)
        assert tooltip.find_edge(blank, [ref], (0, 0, width + 30, height + 40), 0.9, candidates=1) is None


@pytest.mark.parametrize("resolution", ["1920x1080", "2560x1440", "3440x1440", "3840x2160"])
@pytest.mark.parametrize("shift", [0, 5, 13])
def test_bottom_edge_search_skips_lookalikes_at_every_resolution(resolution, shift):
    with game_resolution(resolution):
        pixels = get_ui_coordinates().templates["item_bottom_edge"].img_bgr
        assert pixels is not None
        height, width = pixels.shape[:2]
        frame = np.zeros((6 * height + 200, width + 80, 4), np.uint8)
        area = (10, 8, width + 60, frame.shape[0] - 16)
        assert tooltip._find_bottom_edge(frame, area) is None

        left, top = 10 + shift, 4 * height + 60 + shift
        frame[top : top + height, left : left + width, :3] = pixels
        frame[top + 60 : top + 60 + height, left : left + width, :3] = pixels
        match = tooltip._find_bottom_edge(frame, area)
        assert match is not None
        assert match.region == [left, top, width, height]

        # Only the sampled columns of this lookalike match, so the check of all pixels has to reject it.
        step = int(resolution.split("x")[1]) // 135
        decoy = np.random.default_rng(0).integers(0, 256, pixels.shape, np.uint8)
        decoy[:, ::step] = pixels[:, ::step]
        frame[20 : 20 + height, 10 : 10 + width, :3] = decoy
        match = tooltip._find_bottom_edge(frame, area)
        assert match is not None
        assert match.region == [left, top, width, height]
