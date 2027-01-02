import tkinter as tk
import typing
from types import SimpleNamespace

import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture, MockType

import src.loot.fast as fast_module
from src.game_data import ItemRarity
from src.item import Affix, FilterResult, Item, MatchedFilter
from src.loot.colors import FILTER_COLORS_DEFAULT
from src.loot.fast import FastVisionMode, FeedbackStyle, create_match_text, fast_feedback

STYLE = FeedbackStyle(FILTER_COLORS_DEFAULT, 1)
BUILD = [("Build", "green")]


@pytest.fixture
def mode(mocker: MockerFixture) -> FastVisionMode:
    return FastVisionMode(mocker.Mock(), mocker.Mock())


@pytest.fixture
def evaluator(mocker: MockerFixture):
    evaluator = mocker.patch.object(fast_module, "Filter").return_value.for_scan.return_value
    evaluator.should_keep.return_value = FilterResult(keep=False, matched=[])
    return evaluator


@pytest.fixture
def submit(mocker: MockerFixture, mode: FastVisionMode) -> MockType:
    return mocker.patch.object(mode, "submit")


@pytest.mark.parametrize(
    ("match", "expected"),
    [
        (
            MatchedFilter("Build", aspect_match=True, set_match=True),
            [("Build", "green"), ("  - Aspect", "green"), ("  - Set", "green")],
        ),
        (
            MatchedFilter("Build.Helm", [Affix(name="armor")], missing_affixes=["maximum_life", "dexterity"]),
            [("Build.Helm", "green"), ("  - armor", "green"), ("  - maximum_life", "red")],
        ),
        (MatchedFilter("Mythics always kept", aspect_match=True), [("Mythics always kept", "green")]),
    ],
)
def test_match_text_lists_matches_then_limited_missing_affixes(match, expected) -> None:
    assert create_match_text([match], "green", "red", 1) == expected


@pytest.mark.parametrize(
    ("rarity", "result", "expected"),
    [
        (None, FilterResult(keep=False), None),
        (None, FilterResult(keep=False, skipped=True), None),
        (ItemRarity.Unique, FilterResult(keep=True), [("Unique", "#23fc5d")]),
        (ItemRarity.Mythic, FilterResult(keep=True), [("Mythic (Always Kept)", "#23fc5d")]),
        (None, FilterResult(keep=True), []),
        (
            None,
            FilterResult(keep=True, matched=[MatchedFilter("A"), MatchedFilter("B")]),
            [("B", "#23fc5d"), ("A", "#23fc5d")],
        ),
        (
            None,
            FilterResult(keep=True, matched=[MatchedFilter("Build.AspectUpgrades")]),
            [("Build.AspectUpgrades", "#fca503")],
        ),
    ],
)
def test_fast_feedback(rarity, result, expected) -> None:
    assert fast_feedback(Item(rarity=rarity), result, STYLE) == expected


@pytest.mark.parametrize("ignored", [False, True])
def test_unmatched_and_ignored_items_clear_the_overlay(mode, submit, evaluator, mocker, ignored) -> None:
    mocker.patch.object(fast_module, "is_ignored_item", return_value=ignored)
    mocker.patch.object(fast_module.src.perception, "parse_item_text", return_value=Item())

    mode.on_tts([])

    submit.assert_called_once_with(("clear",))
    assert evaluator.should_keep.call_count == int(not ignored)


def test_fast_mode_reuses_widget_and_refreshes_text_and_timer(mode, mocker: MockerFixture) -> None:
    root = mode.root
    create = mocker.patch.object(fast_module.tk, "Text")
    font = mocker.patch.object(fast_module, "Font").return_value
    font.measure.return_value = 100
    font.metrics.return_value = 20
    font.cget.return_value = 10
    mode.draw(("text", [("old", "red")], None))
    mode.clear_textbox()
    mode.draw(("text", [("new", "green")], None))
    create.assert_called_once()
    box = create.return_value
    box.place_forget.assert_called_once()
    box.delete.assert_called_once_with("1.0", tk.END)
    box.insert.assert_called_with(tk.END, "new\n", "green")
    root.after_cancel.assert_called_once_with(root.after.return_value)


@pytest.mark.parametrize(
    ("configured", "expected"), [(None, (1920.0, 1440.0)), ((300, 500), (300, 500)), ((3800, 2500), (3666, 2100))]
)
def test_fast_textbox_uses_configured_position_or_centered_default(
    mode, monkeypatch, configured, expected, mocker: MockerFixture
) -> None:
    textbox = mocker.patch.object(fast_module.tk, "Text").return_value
    font = mocker.patch.object(fast_module, "Font").return_value
    font.measure.side_effect = lambda value: 170 if value == "  - maximum_life" else 10
    font.metrics.return_value = 20
    monkeypatch.setattr(fast_module, "get_ui_coordinates", lambda: SimpleNamespace(resolution=(3840, 2160)))
    monkeypatch.setattr(
        fast_module,
        "get_settings",
        lambda: SimpleNamespace(
            general=SimpleNamespace(minimum_overlay_font_size=12),
            advanced_options=SimpleNamespace(fast_vision_mode_coordinates=configured),
        ),
    )

    mode.insert_colored_lines([("Build", "green"), ("  - maximum_life", "green")])

    textbox.place.assert_called_once_with(x=expected[0], y=expected[1], width=174, height=60)


def test_draw_dispatches_text_and_queued_clear_on_stop(mode, mocker: MockerFixture) -> None:
    insert = mocker.patch.object(mode, "insert_colored_lines")
    clear = mocker.patch.object(mode, "clear_textbox")

    mode.draw(("text", BUILD, None))
    insert.assert_called_once_with(BUILD)
    clear.assert_not_called()

    mode.on_stop()
    mode.draw_from_queue()
    clear.assert_called_once_with()


def test_identical_draw_renews_timer_until_clear_or_settings_change(mode, mocker: MockerFixture) -> None:
    insert = mocker.patch.object(mode, "insert_colored_lines")
    renew = mocker.patch.object(mode, "refresh_clear_timer")
    mode.draw(("text", BUILD, None))
    mode.draw(("text", BUILD.copy(), None))
    insert.assert_called_once_with(BUILD)
    assert renew.call_count == 2
    mode.clear_textbox()
    mode.draw(("text", BUILD, None))
    mode._invalidate(frozenset({"minimum_overlay_font_size"}))
    mode.draw(("text", BUILD, None))
    assert insert.call_count == 3


def test_decision_cache_tracks_text_rules_and_preferences(mode, submit, evaluator, mocker: MockerFixture) -> None:
    parse = mocker.patch.object(fast_module.src.perception, "parse_item_text", return_value=Item())
    mode.on_tts(["a"])
    mode.on_tts(["a"])
    assert parse.call_count == 1
    mode.on_tts(["b"])
    evaluator.rules = mocker.Mock()
    mode.on_tts(["a"])
    mode._invalidate(frozenset({"general.language"}))
    mode.on_tts(["a"])
    assert evaluator.should_keep.call_count == 4
    assert submit.call_args_list == [mocker.call(("clear",))] * 5


def test_same_fast_feedback_moves_with_the_game(mode, mocker):
    mocker.patch.object(mode, "insert_colored_lines")
    window = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    mocker.patch("src.perception.game_window_roi", return_value=window)
    mode.draw(("text", BUILD, None))
    window["left"] = 3840
    mode.draw(("text", BUILD, None))
    mode.root.geometry.assert_called_with("1920x1080+3840+0")


def test_vendor_hover_shows_the_same_fast_feedback_as_inventory(mode, submit, evaluator) -> None:
    evaluator.should_keep.return_value = FilterResult(True, [MatchedFilter("Build", [Affix(name="strength")])])
    sword = [
        "SKIRMISH WARD",
        "Rare Sword (Slashing)",
        "850 Item Power",
        "1,511 Damage Per Second  (-295)",
        "[1,118 - 1,630] Damage per Hit",
        "1.10 Attacks per Second (Fast)",
        "+95 Weapon Damage [76 - 127] (-12)",
        "+146 Strength +[125 - 149] (-39)",
        "+465 Life on Kill +[438 - 526] (+465)",
        "Empty Socket",
        "Requires Level 70",
    ]
    mode.on_tts([*sword, "Sell Value: 500 Gold", "Right mouse button"])
    mode.on_tts([*sword, "Cost : 233 Pale Mark", "Right mouse button"])
    inventory, vendor = evaluator.should_keep.call_args_list
    assert not inventory.args[0].is_in_shop
    assert vendor.args[0].is_in_shop
    first, second = submit.call_args_list
    assert first.args[0][:2] == second.args[0][:2]
    assert first.args[0][0] == "text"


def test_mouse_feedback_clears_on_slot_exit(mode, evaluator, mocker):
    evaluator.should_keep.return_value = FilterResult(True, [MatchedFilter("Build")])
    mocker.patch.object(fast_module.src.perception, "parse_item_text", return_value=Item())
    mocker.patch.object(fast_module, "pointer_position", side_effect=[(150, 150), (199, 100), (200, 150)])
    mocker.patch.object(fast_module, "monitor_to_window", side_effect=lambda point: point)
    mocker.patch.object(fast_module.SlotGrid, "rectangles", return_value=[(100, 100, 100, 100)])
    textbox = mocker.patch.object(fast_module.tk, "Text").return_value
    font = mocker.patch.object(fast_module, "Font").return_value
    font.measure.return_value = 100
    font.metrics.return_value = 20

    mode.on_tts(["Right mouse button"])
    mode.draw_from_queue()
    delay, poll = mode.root.after.call_args.args
    assert delay < 50
    poll()
    textbox.place_forget.assert_not_called()
    poll()
    textbox.place_forget.assert_called_once()


def test_controller_feedback_uses_timeout_even_with_mouse_over_grid(mode, evaluator, mocker):
    evaluator.should_keep.return_value = FilterResult(True, [MatchedFilter("Build")])
    mocker.patch.object(fast_module.src.perception, "parse_item_text", return_value=Item())
    mocker.patch.object(mode, "insert_colored_lines")
    pointer = mocker.patch.object(fast_module, "pointer_position")

    mode.on_tts(["Action button"])
    mode.draw_from_queue()

    pointer.assert_not_called()
    mode.root.after.assert_called_once_with(5000, mode.clear_textbox)
