import logging
import sys

import pytest

from src import perception
from src.perception import listener
from src.perception.listener import find_item_start, fix_data


def test_listener_identifies_item_start_and_cleans_tts_markers() -> None:
    assert find_item_start(["Noise", "RARE SWORD", "Right mouse button"]) == 1
    assert fix_data("[MARKED AS JUNK]. [FAVORITED ITEM]. Name") == "Name"


def test_loot_filter_controls_are_not_tts_item_start() -> None:
    assert find_item_start(["SELECT ALL", "Checkbox Disabled", "Item Power Range", "Left mouse button"]) is None


@pytest.mark.skipif(sys.platform == "win32", reason="Windows opens the named pipe")
def test_start_connection_is_safe_without_windows_tts() -> None:
    perception.start_connection()

    assert perception.is_connected() is False


def test_champion_offer_does_not_end_the_item(mocker) -> None:
    lines = ["RARE SWORD", "Champions who earn the favor of the season. Right mouse button", "Right mouse button"]
    mocker.patch.object(listener._DATA_QUEUE, "get", side_effect=lines)
    publish = mocker.patch.object(listener.items, "publish")
    mocker.patch.object(listener, "STATE", listener.ListenerState())

    with pytest.raises(StopIteration):
        listener.find_item()
    publish.assert_called_once_with(lines)


def test_completed_menu_text_is_discarded_before_next_item(mocker, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="src.perception.listener")
    lines = ["SELECT ALL", "Left mouse button", "RARE SWORD", "Right mouse button"]
    mocker.patch.object(listener._DATA_QUEUE, "get", side_effect=lines)
    publish = mocker.patch.object(listener.items, "publish")
    mocker.patch.object(listener, "STATE", listener.ListenerState())

    with pytest.raises(StopIteration):
        listener.find_item()
    assert f"Raw TTS payload: {lines[2:]}" in caplog.messages
    publish.assert_called_once_with(lines[2:])


def test_pending_text_starts_at_latest_title():
    pending = []
    for i in range(5000):
        listener._collect(pending, f"Experience: {i} / 10000")
    assert pending == []
    for line in ["RARE HELM", "Armor", "Compass", "SELECT ALL", "AFFIXES", "Item power"]:
        listener._collect(pending, line)
    assert pending == ["Compass", "SELECT ALL", "AFFIXES", "Item power"]


def test_stats_without_title_and_repeated_items(mocker):
    lines = [
        "101 Gold",
        "Experience: 5 / 12",
        "Action button",
        "RARE HELM",
        "Right mouse button",
        "RARE AXE",
        "Action button",
    ]
    mocker.patch.object(listener._DATA_QUEUE, "get", side_effect=lines)
    info = mocker.patch.object(listener.info, "publish")
    items = mocker.patch.object(listener.items, "publish")
    mocker.patch.object(listener, "STATE", listener.ListenerState())
    with pytest.raises(StopIteration):
        listener.find_item()
    assert info.call_args_list == [mocker.call(line) for line in lines[:2]]
    assert items.call_args_list == [mocker.call(lines[3:5]), mocker.call(lines[5:])]
