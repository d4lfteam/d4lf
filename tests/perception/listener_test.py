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
    starts = mocker.spy(listener, "find_item_start")
    publish = mocker.patch.object(listener.items, "publish")
    mocker.patch.object(listener, "STATE", listener.ListenerState())

    with pytest.raises(StopIteration):
        listener.find_item()
    assert f"Raw TTS payload: {lines[2:]}" in caplog.messages
    publish.assert_called_once_with(lines[2:])
    assert starts.call_args.args[0] == lines[2:]


def test_mark_belongs_to_selected_item_and_arrives_after_its_text(mocker):
    lines = ["[FAVORITED ITEM]. SWORD", "[MARKED AS JUNK]. RING", "Right mouse button"]
    mocker.patch.object(listener._DATA_QUEUE, "get", side_effect=lines)
    mocker.patch.object(listener, "STATE", listener.ListenerState())
    seen = []
    mocker.patch.object(listener.items, "publish", side_effect=seen.append)
    mocker.patch.object(listener.marks, "publish", side_effect=seen.append)
    with pytest.raises(StopIteration):
        listener.find_item()
    assert seen == [["RING", "Right mouse button"], ("RING", "junk")]
