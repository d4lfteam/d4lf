from datetime import UTC, datetime, timedelta

# Events run on fixed clocks, so the start of any past event predicts all later ones.
WORLD_BOSS_REFERENCE = datetime(2026, 12, 1, 19, 30, tzinfo=UTC)
WORLD_BOSS_INTERVAL = timedelta(hours=3.5)
LEGION_REFERENCE = datetime(2024, 1, 1, tzinfo=UTC)
LEGION_INTERVAL = timedelta(minutes=25)
# Base game Helltides start every hour on the hour, Nahantu/Skovos ones every other hour on the half hour.
HELLTIDE_REFERENCE = datetime(2024, 1, 1, tzinfo=UTC)
HELLTIDE_INTERVAL = timedelta(hours=1)
EXPANSION_HELLTIDE_REFERENCE = datetime(2026, 12, 30, 10, 30, tzinfo=UTC)
EXPANSION_HELLTIDE_INTERVAL = timedelta(hours=2)
HELLTIDE_DURATION = timedelta(minutes=55)


def until_world_boss(now: datetime) -> timedelta:
    return WORLD_BOSS_INTERVAL - (now - WORLD_BOSS_REFERENCE) % WORLD_BOSS_INTERVAL


def until_legion(now: datetime) -> timedelta:
    return LEGION_INTERVAL - (now - LEGION_REFERENCE) % LEGION_INTERVAL


def _until_change(reference: datetime, interval: timedelta, now: datetime) -> tuple[timedelta, bool]:
    elapsed = (now - reference) % interval
    active = elapsed < HELLTIDE_DURATION
    return (HELLTIDE_DURATION if active else interval) - elapsed, active


def helltide(now: datetime) -> tuple[timedelta, bool]:
    return _until_change(HELLTIDE_REFERENCE, HELLTIDE_INTERVAL, now)


def expansion_helltide(now: datetime) -> tuple[timedelta, bool]:
    return _until_change(EXPANSION_HELLTIDE_REFERENCE, EXPANSION_HELLTIDE_INTERVAL, now)
