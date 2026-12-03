from datetime import UTC, datetime, timedelta

from src.overlay.settings import InfoSettings
from src.overlay.widget import timers as _timers
from src.overlay.widget.widget import BossTimerOverlay


def test_fetch_schedule_selects_next_world_boss(monkeypatch) -> None:
    now = datetime.now(UTC)
    start = (now + timedelta(hours=1)).isoformat()

    class Response:
        def raise_for_status(self) -> None:
            pass

        def json(self):
            return {"world_boss": [{"startTime": start, "boss": "Ashava"}]}

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get(self, _url):
            return Response()

    saved: list[tuple[str, ...]] = []
    monkeypatch.setattr(_timers, "save_info_settings", lambda _values, *keys: saved.append(keys))
    monkeypatch.setattr("src.overlay.widget.timers.httpx2.Client", lambda **_kwargs: Client())

    overlay = object.__new__(BossTimerOverlay)
    overlay.settings = InfoSettings()
    overlay._fetch_schedule()

    assert overlay.settings.next_boss_name == "Ashava"
    assert overlay.synced_wb is not None
    assert overlay.synced_wb[1] == "Ashava"
    assert saved == [("wb_reference", "next_boss_name")]
