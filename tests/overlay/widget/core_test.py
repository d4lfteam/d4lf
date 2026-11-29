from src.overlay.settings import InfoSettings
from src.overlay.widget import core as _widget_core
from src.overlay.widget.widget import BossTimerOverlay


def test_save_settings_persists_relative_position_and_owned_keys(monkeypatch) -> None:
    overlay = object.__new__(BossTimerOverlay)
    overlay.settings = InfoSettings(locked=True, capture_gold_stats=True)
    saved: list[tuple[InfoSettings, tuple[str, ...]]] = []

    def game_window_roi() -> dict[str, int]:
        return {"left": 10, "top": 20}

    def save_settings(values: InfoSettings, *keys: str) -> None:
        saved.append((values, keys))

    def winfo_x(_overlay: BossTimerOverlay) -> int:
        return 110

    def winfo_y(_overlay: BossTimerOverlay) -> int:
        return 220

    monkeypatch.setattr(_widget_core, "game_window_roi", game_window_roi)
    monkeypatch.setattr(_widget_core, "save_info_settings", save_settings)
    monkeypatch.setattr(BossTimerOverlay, "winfo_x", winfo_x)
    monkeypatch.setattr(BossTimerOverlay, "winfo_y", winfo_y)

    overlay._save_settings()

    values, keys = saved[0]
    assert (values.x, values.y) == (100, 200)
    assert {"x", "y", "locked", "capture_gold_stats", "show_gold"} <= set(keys)
    assert not {"session_total_gold", "exp_bar_pos", "check_exp_on_inventory_open"} & set(keys)
