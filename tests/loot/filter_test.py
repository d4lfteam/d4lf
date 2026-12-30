import logging

import pytest

from src import automation
from src.automation import CharInventory, ItemSlot, SlotGrid, Stash
from src.automation import inventory as inventory_module
from src.automation import mouse as mouse_module
from src.game_data import ItemRarity, ItemType
from src.item import Affix, AffixType, FilterResult, Item, MatchedFilter
from src.loot import colors
from src.loot import filter as loot_filter
from src.loot.filter import check_items, run_loot_filter
from src.perception import tts_items, update_window_position
from src.settings import ItemRefreshType, UnfilteredUniquesType, get_settings

HELM = Item(item_type=ItemType.Helm, power=900, affixes=[Affix(name="armor", type=AffixType.greater)])


@pytest.fixture
def actions(mocker):
    return {
        name: mocker.patch.object(loot_filter, function)
        for name, function in (
            ("favorite", "mark_as_favorite"),
            ("junk", "mark_as_junk"),
            ("drop", "drop_item_from_inventory"),
            ("click", "click_pointer"),
        )
    }


@pytest.fixture
def scan(mocker, actions):
    general = get_settings().general
    mocker.patch.object(general, "mark_as_favorite", True)
    mocker.patch.object(general, "auto_use_temper_manuals", True)
    mocker.patch.object(general, "do_not_junk_ancestral_legendaries", True)
    mocker.patch.object(general, "handle_uniques", UnfilteredUniquesType.favorite)
    mocker.patch.object(loot_filter.time, "sleep")
    inventory = CharInventory()
    mocker.patch.object(inventory, "require_slot")
    slots = mocker.patch.object(inventory, "get_item_slots")
    read = mocker.patch.object(inventory, "read_slot")
    evaluator = mocker.patch.object(loot_filter, "Filter").return_value.for_scan.return_value

    def run(item, result=None, *, count=1, **kwargs) -> list[str]:
        slots.return_value = [ItemSlot((index, 0)) for index in range(count)], []
        read.return_value = item
        evaluator.should_keep.return_value = result
        check_items(inventory, ItemRefreshType.no_refresh, **kwargs)
        return [name for name, action in actions.items() if action.called]

    return run


def test_force_without_filter_only_refreshes_item_status(mocker) -> None:
    inventory = mocker.Mock()
    inventory.get_item_slots.return_value = ([], [])
    reset = mocker.patch.object(loot_filter, "reset_item_status")

    check_items(inventory, ItemRefreshType.force_without_filter)

    reset.assert_called_once_with([], inventory)
    inventory.read_slot.assert_not_called()


def test_skipped_items_trigger_no_actions_but_still_check_advanced_tooltips(scan, caplog) -> None:
    with caplog.at_level(logging.WARNING, logger=loot_filter.LOGGER.name):
        assert scan(HELM, FilterResult(skipped=True), count=3) == []

    assert "3 out of 3 non-junk rarity items checked had all greater affixes" in caplog.text


def _item(rarity: ItemRarity, item_type: ItemType = ItemType.Helm, *, is_ancestral: bool = False) -> Item:
    return Item(item_type=item_type, rarity=rarity, is_ancestral=is_ancestral)


@pytest.mark.parametrize(
    ("item", "result", "expected"),
    [
        (_item(ItemRarity.Mythic), FilterResult(skipped=True), []),
        (_item(ItemRarity.Mythic), FilterResult(True), ["favorite"]),
        (_item(ItemRarity.Rare), FilterResult(False), ["junk"]),
        (_item(ItemRarity.Rare), FilterResult(True, [MatchedFilter("Build", [Affix(name="armor")])]), ["favorite"]),
        (_item(ItemRarity.Rare), FilterResult(True, [MatchedFilter("Cosmetics")]), []),
        (_item(ItemRarity.Legendary, is_ancestral=True), FilterResult(False), []),
        (_item(ItemRarity.Legendary), FilterResult(True, [MatchedFilter("Build.AspectUpgrades")]), ["favorite"]),
        (_item(ItemRarity.Legendary), FilterResult(True, [MatchedFilter("AspectUpgrades")]), []),
        (_item(ItemRarity.Unique), FilterResult(False), ["junk"]),
        (_item(ItemRarity.Unique), FilterResult(True), ["favorite"]),
        (_item(ItemRarity.Unique), FilterResult(True, [MatchedFilter("Cosmetics")]), []),
        (_item(ItemRarity.Common, ItemType.Tribute), FilterResult(True, [MatchedFilter("Build")]), ["favorite"]),
        (_item(ItemRarity.Common, ItemType.Sigil), FilterResult(True, [MatchedFilter("Build")]), ["favorite"]),
        (_item(ItemRarity.Common, ItemType.Gem), None, []),
        (_item(ItemRarity.Common, ItemType.TemperManual), None, ["click"]),
        (None, None, []),
    ],
)
def test_filter_result_selects_the_item_action(scan, item, result, expected) -> None:
    assert scan(item, result) == expected


def test_unmatched_items_are_dropped_on_request_and_manuals_stay_unused_beside_the_stash(scan) -> None:
    assert scan(_item(ItemRarity.Common, ItemType.TemperManual), stash_is_open=True) == []
    assert scan(_item(ItemRarity.Rare), FilterResult(False), no_match_action="drop") == ["drop"]


@pytest.mark.parametrize("failure", ["hover", "leave"])
def test_stash_scan_stops_when_the_pointer_loses_its_slot(actions, mocker, failure) -> None:
    stash = Stash()
    mocker.patch.object(stash, "get_item_slots", return_value=([ItemSlot((0, 0))], []))
    mocker.patch.object(
        stash, "read_slot", side_effect=InterruptedError if failure == "hover" else None, return_value=HELM
    )
    mocker.patch.object(stash, "at_slot", return_value=False)
    evaluator = mocker.patch.object(loot_filter, "Filter").return_value.for_scan.return_value
    evaluator.should_keep.return_value = FilterResult(False)

    with pytest.raises(InterruptedError):
        check_items(stash, ItemRefreshType.no_refresh, stash_is_open=True)
    assert not any(action.called for action in actions.values())


@pytest.mark.parametrize(("scan_succeeds", "tabs", "checks"), [(True, [2, 4], 3), (False, [2], 1)])
def test_stash_tabs_are_filtered_before_the_inventory(mocker, scan_succeeds, tabs, checks) -> None:
    mocker.patch.object(get_settings().general, "check_chest_tabs", [2, 4])
    mocker.patch.object(loot_filter.time, "sleep")
    mocker.patch.object(CharInventory, "park_pointer")
    mocker.patch.object(CharInventory, "open", side_effect=AssertionError)
    mocker.patch.object(Stash, "is_open", return_value=True)
    switch = mocker.patch.object(Stash, "switch_to_tab", return_value=True)
    check = mocker.patch.object(loot_filter, "check_items", side_effect=None if scan_succeeds else InterruptedError)

    run_loot_filter(no_match_action="drop")

    assert [call.args[0] for call in switch.call_args_list] == tabs
    assert [type(call.args[0]) for call in check.call_args_list] == [Stash, Stash, CharInventory][:checks]
    assert all(call.kwargs == {"stash_is_open": True} for call in check.call_args_list)


def test_pointer_leaves_the_last_item_before_the_next_tab(mocker, caplog) -> None:
    steps: list[str] = []
    mocker.patch.object(get_settings().general, "check_chest_tabs", [0, 5])
    mocker.patch.object(loot_filter.time, "sleep")
    mocker.patch.object(CharInventory, "park_pointer", side_effect=lambda: steps.append("park"))
    mocker.patch.object(Stash, "is_open", return_value=True)
    # A tooltip over the stash tabs hides which one is active.
    mocker.patch.object(Stash, "switch_to_tab", side_effect=lambda tab: tab == 0 and steps[-1] == "park")
    mocker.patch.object(loot_filter, "check_items", side_effect=lambda *_, **__: steps.append("check"))

    run_loot_filter()

    assert steps == ["park", "check", "park"]
    assert "Stopped before stash tab 6" in caplog.text


@pytest.mark.parametrize("opens", [True, False])
def test_inventory_is_filtered_alone_without_a_stash(mocker, opens) -> None:
    mocker.patch.object(CharInventory, "park_pointer")
    mocker.patch.object(loot_filter, "capture")
    mocker.patch.object(Stash, "is_open", return_value=False)
    mocker.patch.object(CharInventory, "open", return_value=opens)
    save = mocker.patch.object(loot_filter, "save_diagnostic")
    check = mocker.patch.object(loot_filter, "check_items")

    run_loot_filter(ItemRefreshType.force_with_filter, "drop")

    assert check.call_count == int(opens)
    assert save.call_count == int(not opens)
    if opens:
        assert check.call_args.args[1:] == (ItemRefreshType.force_with_filter,)
        assert check.call_args.kwargs == {"no_match_action": "drop"}


class FakeGame:
    def __init__(self) -> None:
        self.foreground = True
        self.speaks = True
        self.late_text: list[str] = []
        self.position = 0, 0
        self.events: list[str] = []
        self.lose_focus_after: tuple[str, int] | None = None
        self.centers = SlotGrid.CHARACTER.centers()[:3]

    def record(self, event: str) -> None:
        assert self.foreground, f"{event} was sent to another window"
        self.events.append(event)
        if self.lose_focus_after == (event, self.events.count(event)):
            self.foreground = False

    def move(self, x: int, y: int) -> None:
        self.position = x, y
        self.record("move")
        if self.speaks and any(max(abs(x - left), abs(y - top)) <= 15 for left, top in self.centers):
            tts_items.publish([self.late_text.pop() if self.late_text else "RING"])


@pytest.fixture
def game(mocker) -> FakeGame:
    update_window_position(0, 0, 1920, 1080)
    fake = FakeGame()
    mocker.patch.object(inventory_module, "is_window_foreground", side_effect=lambda _: fake.foreground)
    mocker.patch.object(mouse_module, "_move_mouse_abs", side_effect=fake.move)
    mocker.patch.object(mouse_module.Mouse, "get_position", side_effect=lambda: fake.position)
    mocker.patch.object(automation, "click_pointer", side_effect=lambda _: fake.record("click"))
    mocker.patch.object(colors, "send", side_effect=fake.record)
    mocker.patch.object(colors, "press", side_effect=fake.record)
    mocker.patch.object(colors, "release", side_effect=lambda key: fake.events.append(f"release {key}"))
    mocker.patch.object(loot_filter.time, "sleep")
    mocker.patch.object(inventory_module, "parse_item_text", side_effect=lambda lines: Item(name=lines[0]))
    mocker.patch.object(get_settings().general, "mark_as_favorite", True)
    mocker.patch.object(Stash, "is_open", return_value=False)
    mocker.patch.object(CharInventory, "is_open", return_value=True)
    return fake


@pytest.fixture
def should_keep(mocker, game):
    slots = [ItemSlot(center) for center in game.centers]
    mocker.patch.object(CharInventory, "get_item_slots", return_value=(slots, []))
    evaluator = mocker.patch.object(loot_filter, "Filter").return_value.for_scan.return_value
    evaluator.should_keep.return_value = FilterResult(False)
    return evaluator.should_keep


KEEP = FilterResult(True, [MatchedFilter("Build", [Affix(name="armor")])])


def test_focused_scan_marks_every_item(game, should_keep) -> None:
    run_loot_filter()

    assert should_keep.call_count == 3
    assert game.events.count("space") == 3


def test_focus_loss_while_hovering_stops_before_the_item_is_read(game, should_keep) -> None:
    game.lose_focus_after = "move", 20

    run_loot_filter()

    should_keep.assert_not_called()
    assert game.events == ["move"] * 20


@pytest.mark.parametrize("action", ["junk", "drop"])
def test_focus_loss_during_evaluation_stops_the_action(game, should_keep, action) -> None:
    def switch_window(_item: Item) -> FilterResult:
        game.foreground = False
        return FilterResult(False)

    should_keep.side_effect = switch_window

    run_loot_filter(no_match_action=action)

    should_keep.assert_called_once()
    assert set(game.events) == {"move"}


@pytest.mark.parametrize(
    ("result", "action", "event", "after"),
    [(KEEP, "junk", "space", []), (FilterResult(False), "drop", "ctrl", ["release ctrl"])],
)
def test_focus_loss_between_inputs_stops_the_sequence(game, should_keep, result, action, event, after) -> None:
    should_keep.return_value = result
    game.lose_focus_after = event, 1

    run_loot_filter(no_match_action=action)

    should_keep.assert_called_once()
    assert game.events[game.events.index(event) :] == [event, *after]


def test_moving_the_pointer_off_the_item_stops_the_scan(game, should_keep) -> None:
    def leave_slot(_item: Item) -> FilterResult:
        game.position = 0, 0
        return FilterResult(False)

    should_keep.side_effect = leave_slot

    run_loot_filter()

    should_keep.assert_called_once()
    assert "space" not in game.events


def test_items_without_new_text_are_skipped(game, should_keep) -> None:
    game.speaks = False

    run_loot_filter()

    should_keep.assert_not_called()
    assert "space" not in game.events


def test_late_text_of_another_item_is_not_used(game, should_keep, caplog) -> None:
    game.late_text = ["AMULET"]

    run_loot_filter()

    assert [call.args[0].name for call in should_keep.call_args_list] == ["RING", "RING"]
    assert "Skipping an item" in caplog.text


def test_focus_loss_during_a_status_reset_stops_repeated_keys(game, mocker) -> None:
    slot = ItemSlot(game.centers[0], is_junk=True)
    mocker.patch.object(CharInventory, "get_item_slots", return_value=([slot], []))
    game.lose_focus_after = "space", 1

    run_loot_filter(ItemRefreshType.force_without_filter)

    assert game.events[-1] == "space"
    assert game.events.count("space") == 1
