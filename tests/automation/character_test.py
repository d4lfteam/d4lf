from typing import TYPE_CHECKING

import cv2
import pytest

if TYPE_CHECKING:
    import numpy as np

from src.automation import CharInventory, character
from src.automation import inventory as inventory_module
from src.perception import crop, update_window_position
from src.settings import BASE_DIR, get_ui_coordinates

BASE_PATH = BASE_DIR / "tests/assets/ui"


def test_open_uses_the_inventory_hotkey_only_while_closed(mocker) -> None:
    mocker.patch.object(character.get_settings().char, "inventory", "i")
    mocker.patch.object(character.time, "sleep")
    mocker.patch.object(inventory_module, "is_window_foreground", return_value=True)
    send = mocker.patch.object(character, "send")
    inventory = CharInventory()
    is_open = mocker.patch.object(inventory, "is_open", side_effect=[True, False, False, True])

    assert inventory.open()
    send.assert_not_called()
    assert inventory.open()
    send.assert_called_once_with("i")
    assert is_open.call_count == 4


def test_open_reports_a_menu_that_never_appears(mocker, caplog) -> None:
    mocker.patch.object(character.time, "sleep")
    mocker.patch.object(inventory_module, "is_window_foreground", return_value=True)
    mocker.patch.object(character, "send")
    mocker.patch.object(character, "run_until_condition", return_value=(False, False))
    inventory = CharInventory()
    mocker.patch.object(inventory, "is_open", return_value=False)

    assert not inventory.open()
    assert "Could not find Char_Inventory after 10 seconds" in caplog.text


def _read(name: str) -> np.ndarray:
    image = cv2.imread(str(BASE_PATH / name))
    assert image is not None
    return image


@pytest.mark.parametrize(
    ("name", "occupied", "junk", "favorites"),
    [
        ("inventory_2036p.webp", [5, 9, 31], [], [5, 9, 31]),
        ("inventory_keys_2036p.webp", list(range(22)), [18, 19, 20], []),
    ],
)
def test_character_inventory_classifies_item_slots(name, occupied, junk, favorites):
    update_window_position(0, 0, 3840, 2036)
    inventory = CharInventory()
    frame = _read(name)
    assert inventory.is_open(frame)
    slots, _ = inventory.get_item_slots(frame)
    centers = inventory.grid.centers()
    assert [s.center for s in slots] == [centers[i] for i in occupied]
    assert [s.center for s in slots if s.is_junk] == [centers[i] for i in junk]
    assert [s.center for s in slots if s.is_fav] == [centers[i] for i in favorites]


def test_live_captures_read_only_the_slot_grid_and_icon(mocker) -> None:
    update_window_position(0, 0, 3840, 2036)
    inventory = CharInventory()
    image = _read("inventory_keys_2036p.webp")
    frame = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    grab = mocker.patch.object(inventory_module, "capture", side_effect=lambda *, region, **_: crop(frame, region))
    assert inventory.get_item_slots() == inventory.get_item_slots(image)
    grab.assert_called_once_with(region=inventory.grid.bounds())

    grab.reset_mock()
    assert inventory.is_open()
    grab.assert_called_once_with(force_new=True, region=tuple(get_ui_coordinates().roi.sort_icon))
