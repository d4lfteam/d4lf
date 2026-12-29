import sys

import pytest

from src.tools.replay.common import Timings
from src.tools.replay.overlays import replay_overlays


@pytest.mark.skipif(sys.platform != "win32", reason="Requires a desktop Tk session")
def test_hidden_overlays_draw_each_round():
    times = Timings()
    replay_overlays(2, times)
    assert {key: len(values) for key, values in times.samples.items()} == {
        "fast_draw": 2,
        "highlight_draw": 2,
        "paragon_draw": 2,
        "paragon_nudge": 2,
        "affixes_open": 2,
        "affix_edit": 2,
        "event_timers": 2,
    }
