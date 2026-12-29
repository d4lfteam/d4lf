import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import httpx2

from src.overlay.settings import save_settings

if TYPE_CHECKING:
    from src.overlay.settings import InfoSettings

LOGGER = logging.getLogger(__name__)

# Diablo 4 Helltides cycle every hour: 55 minutes active, 5 minutes break.
HELLTIDE_INTERVAL = timedelta(hours=1)
HELLTIDE_DURATION = timedelta(minutes=55)
WB_INTERVAL = timedelta(hours=3.5)
LEGION_INTERVAL = timedelta(minutes=25)
LEGION_REFERENCE = datetime(2024, 1, 1, tzinfo=UTC)


def _until_next(reference: datetime, interval: timedelta, now: datetime) -> timedelta:
    return reference - now if reference > now else interval - (now - reference) % interval


class EventSchedule:
    def __init__(self, settings: InfoSettings) -> None:
        self._settings = settings
        self._legion = LEGION_REFERENCE
        self._helltide: datetime | None = None

    def refresh(self) -> None:
        threading.Thread(target=self.fetch, daemon=True).start()

    def fetch(self) -> None:
        try:
            with httpx2.Client(timeout=10) as client:
                response = client.get("https://helltides.com/api/schedule")
            response.raise_for_status()
            data = response.json()
            now = datetime.now(UTC)

            world_bosses = [(datetime.fromisoformat(wb["startTime"]), wb["boss"]) for wb in data.get("world_boss", [])]
            if upcoming := [wb for wb in world_bosses if wb[0] > now]:
                self._settings.wb_reference, boss = min(upcoming)
                save_settings(self._settings, "wb_reference")
                LOGGER.info(f"Auto-synced World Boss: {boss} at {self._settings.wb_reference}")

            legions = [datetime.fromisoformat(legion["startTime"]) for legion in data.get("legion", [])]
            if upcoming_legion := min((start for start in legions if start > now), default=None):
                self._legion = upcoming_legion
                LOGGER.info(f"Auto-synced Legion: {upcoming_legion}")

            helltides = [datetime.fromisoformat(ht["startTime"]) for ht in data.get("helltide", [])]
            if latest_start := max((dt for dt in helltides if dt <= now), default=None) or min(helltides, default=None):
                self._helltide = latest_start
                LOGGER.info(f"Auto-synced Helltide: {latest_start}")
        except (httpx2.HTTPError, KeyError, TypeError, ValueError) as e:
            LOGGER.error(f"Failed to auto-sync from helltides.com: {e}")

    def world_boss(self, now: datetime) -> timedelta:
        return _until_next(self._settings.wb_reference, WB_INTERVAL, now)

    def legion(self, now: datetime) -> timedelta:
        return _until_next(self._legion if self._legion > now else LEGION_REFERENCE, LEGION_INTERVAL, now)

    def helltide(self, now: datetime) -> tuple[timedelta, bool]:
        start = self._helltide or now.replace(minute=0, second=0, microsecond=0)
        if start > now:
            return start - now, False
        elapsed = (now - start) % HELLTIDE_INTERVAL
        active = elapsed < HELLTIDE_DURATION
        return (HELLTIDE_DURATION if active else HELLTIDE_INTERVAL) - elapsed, active
