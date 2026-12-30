from datetime import datetime, timedelta

import pytest

from src.overlay.schedule import expansion_helltide, helltide, until_legion, until_world_boss


# Start times seen in game or published by independent trackers.
@pytest.mark.parametrize("start", ["2026-10-24T14:30Z", "2026-11-20T07:00Z", "2026-12-30T13:00Z"])
def test_world_boss_counts_down_to_observed_starts(start: str) -> None:
    spawn = datetime.fromisoformat(start)

    assert until_world_boss(spawn - timedelta(minutes=10)) == timedelta(minutes=10)
    assert until_world_boss(spawn) == timedelta(hours=3.5)


@pytest.mark.parametrize("start", ["2026-03-18T05:20Z", "2026-10-24T19:55Z", "2026-11-20T06:05Z"])
def test_legion_counts_down_to_observed_starts(start: str) -> None:
    spawn = datetime.fromisoformat(start)

    assert until_legion(spawn - timedelta(minutes=10)) == timedelta(minutes=10)
    assert until_legion(spawn) == timedelta(minutes=25)


@pytest.mark.parametrize(
    ("time", "minutes", "active"), [("12:00", 55, True), ("12:54", 1, True), ("12:55", 5, False), ("13:10", 45, True)]
)
def test_helltide_alternates_between_active_and_break(time: str, minutes: int, active: bool) -> None:
    now = datetime.fromisoformat(f"2026-12-30T{time}Z")

    assert helltide(now) == (timedelta(minutes=minutes), active)


@pytest.mark.parametrize(
    ("time", "minutes", "active"),
    [("17:30", 55, True), ("18:24", 1, True), ("18:25", 65, False), ("18:30", 60, False), ("19:30", 55, True)],
)
def test_expansion_helltide_runs_every_other_hour(time: str, minutes: int, active: bool) -> None:
    now = datetime.fromisoformat(f"2026-12-30T{time}Z")

    assert expansion_helltide(now) == (timedelta(minutes=minutes), active)
