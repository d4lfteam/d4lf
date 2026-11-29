import threading
import typing

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

from src.app.handler import ScriptHandler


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


def test_inventory_hotkey_change_reregisters_hotkeys(mocker: MockerFixture) -> None:
    handler = object.__new__(ScriptHandler)
    handler._runtime_config_lock = threading.RLock()
    handler._clear_key_binds = mocker.Mock()
    handler.setup_key_binds = mocker.Mock()

    handler._on_config_changed(frozenset({"char.inventory"}))

    handler._clear_key_binds.assert_called_once_with()
    handler.setup_key_binds.assert_called_once_with()


def test_unrelated_setting_change_keeps_hotkeys(mocker: MockerFixture) -> None:
    handler = object.__new__(ScriptHandler)
    handler._runtime_config_lock = threading.RLock()
    handler._clear_key_binds = mocker.Mock()
    handler.setup_key_binds = mocker.Mock()

    handler._on_config_changed(frozenset({"general.browser"}))

    handler.setup_key_binds.assert_not_called()
