from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from src.overlay import schedule as schedule_module
from src.overlay.schedule import EventSchedule
from src.overlay.settings import InfoSettings

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    saved: list[tuple[str, ...]] = []
    monkeypatch.setattr(schedule_module, "save_settings", lambda _, *keys: saved.append(keys))
    return saved


def _respond(monkeypatch: pytest.MonkeyPatch, response: httpx2.Response) -> None:
    client = httpx2.Client
    transport = httpx2.MockTransport(lambda _: response)
    monkeypatch.setattr(schedule_module.httpx2, "Client", lambda **_: client(transport=transport))


def test_fetch_uses_the_next_world_boss_and_legion_and_the_current_helltide(
    monkeypatch: pytest.MonkeyPatch, saved: list[tuple[str, ...]]
) -> None:
    now = datetime.now(UTC)

    def starts(*minutes: int) -> list[dict[str, str]]:
        return [{"startTime": (now + timedelta(minutes=offset)).isoformat(), "boss": "Ashava"} for offset in minutes]

    events = {"world_boss": starts(-30, 170, 60), "legion": starts(-5, 45, 20), "helltide": starts(-70, -10, 50)}
    _respond(monkeypatch, httpx2.Response(200, json=events))
    settings = InfoSettings()
    schedule = EventSchedule(settings)
    schedule.fetch()

    assert schedule.world_boss(now) == timedelta(minutes=60)
    assert schedule.legion(now) == timedelta(minutes=20)
    assert schedule.helltide(now) == (timedelta(minutes=45), True)
    assert settings.wb_reference == now + timedelta(minutes=60)
    assert saved == [("wb_reference",)]


@pytest.mark.parametrize(
    "response", [httpx2.Response(503), httpx2.Response(200, text="<html>"), httpx2.Response(200, json={"legion": [{}]})]
)
def test_failed_fetch_is_logged_and_keeps_the_schedule(
    monkeypatch: pytest.MonkeyPatch,
    saved: list[tuple[str, ...]],
    caplog: pytest.LogCaptureFixture,
    response: httpx2.Response,
) -> None:
    _respond(monkeypatch, response)
    schedule = EventSchedule(InfoSettings())
    before = schedule.world_boss(NOON), schedule.legion(NOON), schedule.helltide(NOON)
    schedule.fetch()

    assert (schedule.world_boss(NOON), schedule.legion(NOON), schedule.helltide(NOON)) == before
    assert "Failed to auto-sync from helltides.com" in caplog.text
    assert saved == []


def test_events_repeat_after_the_last_known_start() -> None:
    schedule = EventSchedule(InfoSettings(wb_reference=NOON))
    schedule._legion = NOON

    assert schedule.world_boss(NOON) == timedelta(hours=3.5)
    assert schedule.world_boss(NOON + timedelta(hours=8)) == timedelta(hours=2.5)
    # The fixed 25-minute cadence applies once the synced event has passed.
    assert schedule.legion(NOON - timedelta(minutes=3)) == timedelta(minutes=3)
    assert schedule.legion(datetime(2024, 1, 1, 0, 30, tzinfo=UTC) + timedelta(days=3650)) <= timedelta(minutes=25)


@pytest.mark.parametrize(
    ("minutes", "expected"), [(10, (45, True)), (54, (1, True)), (55, (5, False)), (70, (45, True)), (-2, (2, False))]
)
def test_helltide_alternates_between_active_and_break(minutes: int, expected: tuple[int, bool]) -> None:
    schedule = EventSchedule(InfoSettings())
    schedule._helltide = NOON

    assert schedule.helltide(NOON + timedelta(minutes=minutes)) == (timedelta(minutes=expected[0]), expected[1])
