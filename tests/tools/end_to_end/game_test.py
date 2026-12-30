import sys

import numpy as np
import pytest

if sys.platform != "win32":
    pytest.skip("The end-to-end benchmark requires Windows", allow_module_level=True)

from src.tools.end_to_end.game import COLORS, feedback, presses_between


@pytest.mark.parametrize("name", COLORS)
def test_feedback_recognizes_each_overlay_color(name):
    image = np.zeros((20, 20, 4), np.uint8)
    red, green, blue = bytes.fromhex(COLORS[name][1:])
    image[:5, :, :3] = blue, green, red
    assert feedback(image, 100) == name
    assert feedback(image, 101) is None


@pytest.mark.parametrize(
    ("current", "wanted", "presses"),
    [
        ("unmarked", "junk", 1),
        ("unmarked", "favorite", 2),
        ("junk", "favorite", 1),
        ("junk", "unmarked", 2),
        ("favorite", "unmarked", 1),
        ("favorite", "junk", 2),
        ("junk", "junk", 0),
    ],
)
def test_presses_follow_the_game_mark_cycle(current, wanted, presses):
    assert presses_between(current, wanted) == presses
