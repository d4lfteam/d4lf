import numpy as np
import pytest

from src.perception.tooltip import edges
from src.settings import get_ui_coordinates
from src.tools.replay.common import game_resolution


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
            mocker.patch.object(edges, "_refine", return_value=None)
        match = edges.find_edge(frame, [ref], (10, 8, width + 60, height + 48), 0.9, candidates=1)
        assert match is not None
        assert match.region == [31, 27, width, height]
        assert edges.find_edge(np.zeros_like(frame), [ref], (0, 0, width + 30, height + 40), 0.9, candidates=1) is None


def test_edge_can_span_entire_search_width():
    pixels = get_ui_coordinates().templates["item_bottom_edge"].img_bgr
    assert pixels is not None
    height, width = pixels.shape[:2]
    frame = np.pad(pixels, ((8, 8), (0, 0), (0, 0)))
    match = edges.find_edge(frame, ["item_bottom_edge"], (0, 0, width, height + 16), 0.9, candidates=1)
    assert match is not None
    assert match.region == [0, 8, width, height]
