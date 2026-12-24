import logging

import pytest

from src.perception import listener
from src.perception.listener import Publisher, filter_data, find_item_start, fix_data


def test_listener_identifies_item_start_and_cleans_tts_markers() -> None:
    assert find_item_start(["Noise", "RARE SWORD", "Right mouse button"]) == 1
    assert filter_data("Champions who earn the favor of the season")
    assert fix_data("[MARKED AS JUNK]. [FAVORITED ITEM]. Name") == "Name"


def test_loot_filter_controls_are_not_tts_item_start() -> None:
    assert find_item_start(["SELECT ALL", "Checkbox Disabled", "Item Power Range", "Left mouse button"]) is None


def test_listener_item_publication_logs_raw_tts_payload(caplog) -> None:
    payload = ["RARE SWORD", "Right mouse button"]

    with caplog.at_level(logging.DEBUG, logger="src.perception.listener"):
        Publisher().publish_item(payload)

    assert f"Raw TTS payload: {payload}" in caplog.messages


def test_completed_menu_text_is_discarded_before_next_item(mocker) -> None:
    lines = ["SELECT ALL", "Left mouse button", "RARE SWORD", "Right mouse button"]
    mocker.patch.object(listener._DATA_QUEUE, "get", side_effect=lines)
    starts = mocker.spy(listener, "find_item_start")
    publish = mocker.patch.object(Publisher, "publish_item")
    mocker.patch.object(listener, "STATE", listener.ListenerState())

    with pytest.raises(StopIteration):
        Publisher().find_item()
    publish.assert_called_once_with(lines[2:])
    assert starts.call_args.args[0] == lines[2:]
