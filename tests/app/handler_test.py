import threading
from typing import TYPE_CHECKING

import pytest

from src.app import handler as handler_module
from src.app.handler import ScriptHandler
from src.settings import get_settings

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture


def test_loot_interaction_stops_and_restarts_running_vision_mode(mocker: MockerFixture) -> None:
    handler = object.__new__(ScriptHandler)
    handler.loot_interaction_thread = threading.Thread()
    handler.did_stop_scripts = False
    handler.run_vision_mode = mocker.Mock()

    vision_mode = mocker.Mock()
    vision_mode.running.return_value = True
    handler.vision_mode = vision_mode
    action = mocker.Mock()

    handler._wrapper_run_loot_interaction_method(action)

    action.assert_called_once_with()
    vision_mode.stop.assert_called_once_with()
    handler.run_vision_mode.assert_called_once_with()
    assert handler.loot_interaction_thread is None


@pytest.mark.parametrize(
    ("changed_key", "hotkeys", "catalog"),
    [("char.inventory", 1, 0), ("general.language", 0, 1), ("general.browser", 0, 0)],
)
def test_changed_settings_reload_only_what_depends_on_them(
    mocker: MockerFixture, changed_key: str, hotkeys: int, catalog: int
) -> None:
    handler = object.__new__(ScriptHandler)
    handler._runtime_config_lock = threading.RLock()
    handler._config = get_settings()
    handler._clear_key_binds = mocker.Mock()
    handler.setup_key_binds = mocker.Mock()
    load_catalog = mocker.patch.object(handler_module, "GameCatalog").return_value.load_data

    handler._on_config_changed(frozenset({changed_key}))

    assert handler._clear_key_binds.call_count == handler.setup_key_binds.call_count == hotkeys
    assert load_catalog.call_count == catalog


def test_paragon_overlay_pauses_vision_mode_until_it_is_closed(
    mocker: MockerFixture, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    handler = object.__new__(ScriptHandler)
    handler.paragon_overlay_thread = None
    handler._config = mocker.Mock(user_dir=tmp_path)
    handler.vision_mode = vision_mode = mocker.Mock()
    vision_mode.running.side_effect = [True, False]
    closed = threading.Event()
    mocker.patch.object(handler_module, "run_paragon_overlay", closed.wait)
    mocker.patch.object(handler_module, "request_close_paragon", closed.set)

    handler.toggle_paragon_overlay()
    assert "No profile YAML files found" in caplog.text
    vision_mode.stop.assert_called_once_with()
    vision_mode.start.assert_not_called()

    handler.toggle_paragon_overlay()
    vision_mode.start.assert_called_once_with()
    assert handler.paragon_overlay_thread is None


def test_inventory_scan_waits_for_loot_interaction(mocker: MockerFixture) -> None:
    handler = object.__new__(ScriptHandler)
    tracker = mocker.patch.object(handler_module, "InventoryExpTracker").return_value
    handler.loot_interaction_thread = threading.Thread()
    handler._on_inventory_open()
    tracker.on_inventory_open.assert_not_called()
    handler.loot_interaction_thread = None
    handler._on_inventory_open()
    tracker.on_inventory_open.assert_called_once_with()
