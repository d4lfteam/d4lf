import logging

import pytest

from src.automation import CharInventory, ItemSlot, Stash
from src.game_data import ItemRarity, ItemType
from src.item import Affix, AffixType, FilterResult, Item, MatchedFilter
from src.loot import filter as loot_filter
from src.loot.filter import check_items, run_loot_filter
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
    mocker.patch.object(inventory, "hover_item_with_delay")
    slots = mocker.patch.object(inventory, "get_item_slots")
    parse = mocker.patch.object(loot_filter.src.perception, "parse_item_text")
    evaluator = mocker.patch.object(loot_filter, "Filter").return_value.for_scan.return_value

    def run(item, result=None, *, count=1, **kwargs) -> list[str]:
        slots.return_value = [ItemSlot((index, 0)) for index in range(count)], []
        parse.return_value = item
        evaluator.should_keep.return_value = result
        assert check_items(inventory, ItemRefreshType.no_refresh, **kwargs)
        return [name for name, action in actions.items() if action.called]

    return run


def test_force_without_filter_only_refreshes_item_status(mocker) -> None:
    inventory = mocker.Mock()
    inventory.get_item_slots.return_value = ([], [])
    reset = mocker.patch.object(loot_filter, "reset_item_status")

    assert check_items(inventory, ItemRefreshType.force_without_filter)

    reset.assert_called_once_with([], inventory)
    inventory.hover_item_with_delay.assert_not_called()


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

    assert not check_items(stash, ItemRefreshType.no_refresh, stash_is_open=True)
    assert not any(action.called for action in actions.values())


@pytest.mark.parametrize(("scan_succeeds", "tabs", "checks"), [(True, [2, 4], 3), (False, [2], 1)])
def test_stash_tabs_are_filtered_before_the_inventory(mocker, scan_succeeds, tabs, checks) -> None:
    mocker.patch.object(get_settings().general, "check_chest_tabs", [2, 4])
    mocker.patch.object(loot_filter.time, "sleep")
    mocker.patch.object(loot_filter, "move_pointer")
    mocker.patch.object(CharInventory, "open", side_effect=AssertionError)
    mocker.patch.object(Stash, "is_open", return_value=True)
    switch = mocker.patch.object(Stash, "switch_to_tab", return_value=True)
    check = mocker.patch.object(loot_filter, "check_items", return_value=scan_succeeds)

    run_loot_filter(no_match_action="drop")

    assert [call.args[0] for call in switch.call_args_list] == tabs
    assert [type(call.args[0]) for call in check.call_args_list] == [Stash, Stash, CharInventory][:checks]
    assert all(call.kwargs == {"stash_is_open": True} for call in check.call_args_list)


@pytest.mark.parametrize("opens", [True, False])
def test_inventory_is_filtered_alone_without_a_stash(mocker, opens) -> None:
    mocker.patch.object(loot_filter, "move_pointer")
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
