import tkinter as tk
import typing
from types import SimpleNamespace

import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

import src.loot.fast as fast_module
from src.game_data import ItemRarity
from src.item import Affix, FilterResult, Item, MatchedFilter
from src.loot.fast import FastVisionMode, create_match_text, fast_feedback
from src.settings import get_settings


def _new_fast_mode(mocker: MockerFixture) -> FastVisionMode:
    return FastVisionMode(mocker.Mock(), mocker.Mock())


def test_fast_mode_preserves_match_details_and_feedback() -> None:
    assert create_match_text([MatchedFilter("Build", aspect_match=True, set_match=True)], "green", "red") == [
        ("Build", "green"),
        ("  - Aspect", "green"),
        ("  - Set", "green"),
    ]
    assert fast_feedback(Item(), FilterResult(keep=False, matched=[])) is None
    assert fast_feedback(Item(rarity=ItemRarity.Unique), FilterResult(keep=True, matched=[])) == [("Unique", "#23fc5d")]


def test_fast_mode_lists_missing_affixes_after_matched_ones_in_missing_color(mocker: MockerFixture) -> None:
    mocker.patch.object(get_settings().advanced_options, "max_missing_affixes_shown", 10)
    match = MatchedFilter("Build.Helm", [Affix(name="armor")], missing_affixes=["maximum_life"])

    assert create_match_text([match], "green", "red") == [
        ("Build.Helm", "green"),
        ("  - armor", "green"),
        ("  - maximum_life", "red"),
    ]


def test_fast_mode_has_no_result_for_a_skipped_item() -> None:
    assert fast_feedback(Item(), FilterResult(keep=False, matched=[], skipped=True)) is None


def test_fast_mode_omits_redundant_aspect_for_always_kept_mythics() -> None:
    assert fast_feedback(
        Item(rarity=ItemRarity.Mythic),
        FilterResult(keep=True, matched=[MatchedFilter("Mythics always kept", aspect_match=True)]),
    ) == [("Mythics always kept", "#23fc5d")]


def test_fast_mode_clears_unmatched_items_without_drawing(monkeypatch, mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    mode.request_clear = mocker.Mock()
    mode.request_draw = mocker.Mock()

    monkeypatch.setattr(fast_module, "is_ignored_item", lambda _item: False)
    monkeypatch.setattr(fast_module.src.perception, "parse_item_text", lambda _lines: Item())
    evaluator = mocker.patch.object(fast_module, "Filter").return_value.for_scan.return_value
    evaluator.should_keep.return_value = FilterResult(keep=False, matched=[])

    mode.on_tts([])

    mode.request_clear.assert_called_once_with()
    mode.request_draw.assert_not_called()


def test_fast_mode_reuses_widget_and_refreshes_text_and_timer(mocker: MockerFixture) -> None:
    root = mocker.Mock()
    mode = FastVisionMode(root, mocker.Mock())
    create = mocker.patch.object(fast_module.tk, "Text")
    font = mocker.patch.object(fast_module, "Font").return_value
    font.measure.return_value = 100
    font.metrics.return_value = 20
    font.cget.return_value = 10
    mode.insert_colored_lines([("old", "red")])
    mode.clear_textbox()
    mode.insert_colored_lines([("new", "green")])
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
    monkeypatch, configured, expected, mocker: MockerFixture
) -> None:
    mode = _new_fast_mode(mocker)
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


def test_draw_dispatches_text_and_clear(mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    insert = mocker.patch.object(mode, "insert_colored_lines")
    clear = mocker.patch.object(mode, "clear_textbox")

    mode.draw(("text", [("Build", "green")]))
    insert.assert_called_once_with([("Build", "green")])
    clear.assert_not_called()

    mode.draw(("clear",))
    clear.assert_called_once_with()


def test_on_stop_queues_a_clear(mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    clear = mocker.patch.object(mode, "clear_textbox")

    mode.on_stop()
    mode.draw_from_queue()

    clear.assert_called_once_with()


def test_identical_draw_renews_timer_until_clear_or_settings_change(mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    insert = mocker.patch.object(mode, "insert_colored_lines")
    renew = mocker.patch.object(mode, "refresh_clear_timer")
    lines = [("Build", "green")]
    mode.draw(("text", lines))
    mode.draw(("text", lines.copy()))
    insert.assert_called_once_with(lines)
    renew.assert_called_once()
    mode.clear_textbox()
    mode.draw(("text", lines))
    mode._invalidate(frozenset({"minimum_overlay_font_size"}))
    mode.draw(("text", lines))
    assert insert.call_count == 3


def test_decision_cache_tracks_text_rules_and_preferences(mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    mode.request_clear = mocker.Mock()
    parse = mocker.patch.object(fast_module.src.perception, "parse_item_text", return_value=Item())
    evaluator = mocker.patch.object(fast_module, "Filter").return_value.for_scan.return_value
    evaluator.should_keep.return_value = FilterResult(False, [])
    mode.on_tts(["a"])
    mode.on_tts(["a"])
    assert parse.call_count == 1
    mode.on_tts(["b"])
    evaluator.rules = mocker.Mock()
    mode.on_tts(["a"])
    mode._invalidate(frozenset({"general.language"}))
    mode.on_tts(["a"])
    assert evaluator.should_keep.call_count == 4
    assert mode.request_clear.call_count == 5


def test_same_fast_feedback_moves_with_the_game(mocker):
    root = mocker.Mock()
    mode = FastVisionMode(root, mocker.Mock())
    mocker.patch.object(mode, "insert_colored_lines")
    window = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    mocker.patch("src.perception.game_window_roi", return_value=window)
    mode.draw(("text", [("item", "red")]))
    window["left"] = 3840
    mode.draw(("text", [("item", "red")]))
    root.geometry.assert_called_with("1920x1080+3840+0")


def test_vendor_hover_shows_the_same_fast_feedback_as_inventory(mocker: MockerFixture) -> None:
    mode = _new_fast_mode(mocker)
    draw = mocker.patch.object(mode, "request_draw")
    evaluator = mocker.patch.object(fast_module, "Filter").return_value.for_scan.return_value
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
    assert draw.call_count == 2
    assert draw.call_args_list[0] == draw.call_args_list[1]
