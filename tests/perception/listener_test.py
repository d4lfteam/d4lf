import logging

import pytest

from src.perception import listener
from src.perception.listener import filter_data, find_item_start, fix_data


def test_listener_identifies_item_start_and_cleans_tts_markers() -> None:
    assert find_item_start(["Noise", "RARE SWORD", "Right mouse button"]) == 1
    assert filter_data("Champions who earn the favor of the season")
    assert fix_data("[MARKED AS JUNK]. [FAVORITED ITEM]. Name") == "Name"


def test_loot_filter_controls_are_not_tts_item_start() -> None:
    assert find_item_start(["SELECT ALL", "Checkbox Disabled", "Item Power Range", "Left mouse button"]) is None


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
