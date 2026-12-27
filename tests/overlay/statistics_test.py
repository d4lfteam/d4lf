import time
from dataclasses import replace

from src.overlay import statistics as _statistics
from src.overlay.settings import InfoSettings
from src.overlay.statistics import StatsSnapshot, subscribe_stats, unsubscribe_stats


def test_statistics_publishes_a_snapshot_without_lifecycle(monkeypatch) -> None:
    monkeypatch.setattr(_statistics, "load_settings", lambda: InfoSettings(capture_exp_stats=True))
    stats = _statistics._SessionStats()
    received: list[StatsSnapshot] = []
    subscribe_stats(received.append)

    try:
        stats.on_info_stat("Level 10 Experience: 100 / 500")
    finally:
        unsubscribe_stats(received.append)

    assert received == [StatsSnapshot(total_exp=0, t2l="-")]


def test_experience_increments_and_reset_clears_session(monkeypatch) -> None:
    monkeypatch.setattr(_statistics, "load_settings", lambda: InfoSettings(capture_exp_stats=True))
    monkeypatch.setattr(_statistics, "save_settings", lambda *_args: None)
    stats = _statistics._SessionStats()
    monkeypatch.setattr(_statistics, "_notify", lambda _: None)
    stats.on_info_stat("Level 10 Experience: 100 / 500")
    stats.start_time = time.time() - 3600
    stats.on_info_stat("Level 10 Experience: 250 / 500")
    assert stats.total_exp == 150
    stats.reset_exp()
    assert stats.total_exp == 0
    assert stats.last_exp is None


def test_gold_updates_only_after_three_monotonic_observations(monkeypatch) -> None:
    monkeypatch.setattr(_statistics, "load_settings", lambda: InfoSettings(capture_gold_stats=True))
    monkeypatch.setattr(_statistics, "save_settings", lambda *_args: None)
    stats = _statistics._SessionStats()
    monkeypatch.setattr(_statistics, "_notify", lambda _: None)

    stats.on_info_stat("1,000 Gold")
    stats.on_info_stat("1,100 Gold")
    stats.on_info_stat("1,100 Gold")
    assert stats.total_gold == 0

    stats.on_info_stat("1,100 Gold")

    assert stats.total_gold == 100


def test_verified_totals_are_saved_and_restored_without_qsettings(monkeypatch) -> None:
    stored = InfoSettings(capture_gold_stats=True, capture_exp_stats=True, session_total_gold=50, session_total_exp=25)

    def save_settings(values: InfoSettings, *keys: str) -> None:
        for key in keys:
            setattr(stored, key, getattr(values, key))

    monkeypatch.setattr(_statistics, "load_settings", lambda: replace(stored))
    monkeypatch.setattr(_statistics, "save_settings", save_settings)
    notifications: list[StatsSnapshot] = []
    monkeypatch.setattr(_statistics, "_notify", notifications.append)

    stats = _statistics._SessionStats()
    stats.on_info_stat("1,000 Gold")
    stats.on_info_stat("1,100 Gold")
    stats.on_info_stat("1,100 Gold")
    stats.on_info_stat("1,100 Gold")
    stats.on_info_stat("Level 10 Experience: 100 / 500")
    stats.on_info_stat("Level 10 Experience: 250 / 500")

    assert stored.session_total_gold == 150
    assert stored.session_total_exp == 175
    assert notifications[0] == StatsSnapshot(total_gained=50)
    assert notifications[1] == StatsSnapshot(gph=0, total_gained=150)
    assert notifications[2] == StatsSnapshot(total_exp=25, t2l="-")
    restored = _statistics._SessionStats()
    assert restored.total_gold == 150
    assert restored.total_exp == 175


def test_gold_spending_and_implausible_jumps_only_update_baseline(monkeypatch) -> None:
    monkeypatch.setattr(_statistics, "load_settings", lambda: InfoSettings(capture_gold_stats=True))
    monkeypatch.setattr(_statistics, "save_settings", lambda *_args: None)
    stats = _statistics._SessionStats()
    stats.on_info_stat("50,000,000 Gold")
    for balance in (100, 20_000_000, 20_000_050):
        for _ in range(3):
            stats.on_info_stat(f"{balance:,} Gold")
    assert stats.total_gold == 50
