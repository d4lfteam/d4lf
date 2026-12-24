import pytest

from src.tools.benchmark import Case, Timings, cases, replay
from src.tools.replay.common import game_resolution


@pytest.mark.parametrize("case", cases(), ids=lambda case: case.name)
def test_benchmark_replays_reference_geometry(case: Case) -> None:
    with game_resolution("3840x2160"):
        times = Timings()
        replay(case, case.frame(), times)
        assert set(times.report()) == {"detect", "confirm", "histogram", "markers"}
