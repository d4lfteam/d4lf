from typing import ClassVar, Never

from src.loot import orchestration as _orchestration
from src.settings import ItemRefreshType


def test_loot_filter_processes_stash_tabs_before_inventory(monkeypatch) -> None:
    calls = []

    class Settings:
        class General:
            check_chest_tabs: ClassVar[list[int]] = [2, 4]

        general = General()

    class Stash:
        def is_open(self) -> bool:
            return True

        def switch_to_tab(self, tab) -> bool:
            calls.append(("tab", tab))
            return True

    class Inventory:
        def open(self) -> Never:
            raise AssertionError

    monkeypatch.setattr(_orchestration, "get_settings", Settings)
    monkeypatch.setattr(_orchestration, "Stash", Stash)
    monkeypatch.setattr(_orchestration, "CharInventory", Inventory)
    monkeypatch.setattr(_orchestration, "move_pointer", lambda *pos: calls.append(("pointer", pos)))
    monkeypatch.setattr(_orchestration, "abs_window_to_monitor", lambda pos: pos)

    def check_items(*args, **kwargs):
        calls.append(("check", args, kwargs))
        return True

    monkeypatch.setattr(_orchestration, "check_items", check_items)
    _orchestration.run_loot_filter(ItemRefreshType.no_refresh)
    assert [call[0:2] for call in calls if call[0] == "tab"] == [("tab", 2), ("tab", 4)]
    assert [call[0] for call in calls].count("check") == 3

    calls.clear()
    monkeypatch.setattr(_orchestration, "check_items", lambda *_args, **_kwargs: False)
    _orchestration.run_loot_filter(ItemRefreshType.no_refresh)
    assert [call for call in calls if call[0] == "tab"] == [("tab", 2)]
