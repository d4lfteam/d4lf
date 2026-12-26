from src import overlay
from src.overlay import tracking as _tracking


def test_overlay_facade_delegates_busy_check(monkeypatch) -> None:
    overlay.set_busy_checker(lambda: True)

    assert _tracking._STATE.busy_checker()
