import time

from src.overlay import InventoryExpTracker, set_busy_checker


def test_inventory_tracker_cooldown_survives_new_facade_instance(monkeypatch) -> None:
    first = InventoryExpTracker()
    now = time.time()
    monkeypatch.setattr(first, "last_hover_time", now)
    second = InventoryExpTracker()
    assert second.last_hover_time == now


def test_busy_app_skips_experience_refresh(mocker, monkeypatch) -> None:
    tracker = InventoryExpTracker()
    monkeypatch.setattr(tracker, "busy_checker", tracker.busy_checker)
    mocker.patch("src.overlay.tracking.BOSS_TIMER_SLOT.is_open", return_value=True)
    load = mocker.patch("src.overlay.tracking.load_settings")
    load.return_value.capture_exp_stats = False
    set_busy_checker(lambda: True)
    tracker.on_inventory_open()
    load.assert_not_called()
    set_busy_checker(lambda: False)
    tracker.on_inventory_open()
    load.assert_called_once_with()
