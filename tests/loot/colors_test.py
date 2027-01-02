import typing

import pytest

from src.automation import ItemSlot
from src.loot import colors
from src.loot.colors import FILTER_COLORS_COLORBLIND, FILTER_COLORS_DEFAULT, get_filter_colors, visible_missing_affixes
from src.perception import tts_marks
from src.settings import MoveItemsType, get_settings

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.mark.parametrize(
    ("limit", "expected"), [(0, []), (2, ["maximum_life", "armor"]), (5, ["maximum_life", "armor", "dexterity"])]
)
def test_visible_missing_affixes_keeps_profile_order_up_to_the_limit(
    limit: int, expected: list[str], mocker: MockerFixture
) -> None:
    mocker.patch.object(get_settings().advanced_options, "max_missing_affixes_shown", limit)

    assert visible_missing_affixes(["maximum_life", "armor", "dexterity"]) == expected


def test_colorblind_setting_switches_palette(mocker: MockerFixture) -> None:
    general = get_settings().general
    mocker.patch.object(general, "colorblind_mode", True)
    assert get_filter_colors() == FILTER_COLORS_COLORBLIND
    general.colorblind_mode = False
    assert get_filter_colors() == FILTER_COLORS_DEFAULT


def test_mark_waits_only_for_the_expected_item_and_status(mocker):
    event = mocker.patch.object(colors, "Event").return_value
    guard = mocker.Mock()
    expected = iter([MoveItemsType.junk, MoveItemsType.favorites])

    def send(key):
        assert key == "space"
        status = next(expected)
        tts_marks.publish(("HELM", status))
        tts_marks.publish(("RING", MoveItemsType.unmarked))
        event.set.assert_not_called()
        tts_marks.publish(("RING", status))
        event.set.assert_called_once()
        event.set.reset_mock()

    mocker.patch.object(colors, "send", side_effect=send)
    colors.mark_as_favorite(guard, "RING")

    assert guard.call_count == 2
    assert event.wait.call_args_list == [mocker.call(0.17), mocker.call(0.13)]
    tts_marks.publish(("RING", MoveItemsType.favorites))
    event.set.assert_not_called()


def test_reset_skips_unmarked_slots_without_waiting(mocker):
    sleep = mocker.patch.object(colors.time, "sleep")
    send = mocker.patch.object(colors, "send")
    inventory = mocker.Mock()
    colors.reset_item_status([ItemSlot((1, 1))], inventory)

    sleep.assert_not_called()
    send.assert_not_called()
    inventory.hover_item_with_delay.assert_not_called()
    inventory.park_pointer.assert_not_called()
