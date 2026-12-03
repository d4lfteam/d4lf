from typing import TYPE_CHECKING

from src.overlay.settings import InfoSettings
from src.overlay.widget.widget import BossTimerOverlay

if TYPE_CHECKING:
    from src.type_aliases import JsonValue


class _Packable:
    pack_calls: list[dict[str, JsonValue]]

    def __init__(self) -> None:
        self.pack_calls = []

    def pack(self, **kwargs: JsonValue) -> None:
        self.pack_calls.append(kwargs)

    def pack_forget(self) -> None:
        pass


def test_repack_shows_only_enabled_timer_groups(monkeypatch) -> None:
    overlay = object.__new__(BossTimerOverlay)
    overlay.settings = InfoSettings(show_legion=False, show_ht=False)
    overlay._gold_initialized = False
    overlay._exp_initialized = False
    groups = {
        name: _Packable() for name in ("wb_group", "legion_group", "ht_group", "stats_group", "exp_group", "t2l_group")
    }
    for name, group in groups.items():
        monkeypatch.setattr(BossTimerOverlay, name, group, raising=False)

    overlay._repack()

    assert groups["wb_group"].pack_calls == [{"side": "left", "anchor": "center", "padx": 2}]
    assert groups["legion_group"].pack_calls == []
    assert groups["ht_group"].pack_calls == []
