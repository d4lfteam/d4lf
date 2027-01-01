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
    ("img_res", "input_img"),
    [
        ((1920, 1080), "char_inv_open_1080p.png"),
        ((2560, 1440), "char_inv_open_1440p.png"),
        ((3440, 1440), "char_inv_open_1440p_wide.png"),
        ((5120, 1440), "char_inv_open_1440p_ultra_wide.png"),
        ((3840, 2160), "char_inv_open_2160p.png"),
    ],
)
def test_character_inventory_detects_open_inventory(img_res, input_img) -> None:
    update_window_position(0, 0, *img_res)

    assert CharInventory().is_open(_read(input_img))


@pytest.mark.parametrize(
    ("img_res", "input_img", "occupied", "junk", "fav"),
    [
        ((1920, 1080), "char_inventory_fav_junk_1080p.png", 13, 2, 7),
        ((1920, 1080), "char_inventory_fav_junk_1080p_2.png", 31, 18, 3),
        ((3440, 1440), "char_inv_open_1440p_wide.png", 12, 0, 0),
    ],
)
def test_character_inventory_classifies_item_slots(img_res, input_img, occupied, junk, fav) -> None:
    update_window_position(0, 0, *img_res)

    occupied_slots, _ = CharInventory().get_item_slots(_read(input_img))

    assert len(occupied_slots) == occupied
    assert sum(slot.is_junk for slot in occupied_slots) == junk
    assert sum(slot.is_fav for slot in occupied_slots) == fav


def test_live_captures_read_only_the_slot_grid_and_icon(mocker) -> None:
    update_window_position(0, 0, 1920, 1080)
    inventory = CharInventory()
    image = _read("char_inventory_fav_junk_1080p.png")
    frame = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    grab = mocker.patch.object(inventory_module, "capture", side_effect=lambda *, region: crop(frame, region))
    assert inventory.get_item_slots() == inventory.get_item_slots(image)
    grab.assert_called_once_with(region=inventory.grid.bounds())

    opened = cv2.cvtColor(_read("char_inv_open_1080p.png"), cv2.COLOR_BGR2BGRA)
    grab = mocker.patch.object(character, "capture", side_effect=lambda *, region: crop(opened, region))
    assert inventory.is_open()
    grab.assert_called_once_with(region=tuple(get_ui_coordinates().roi.sort_icon))


def test_open_icon_revalidates_changed_pixels(mocker) -> None:
    update_window_position(0, 0, 1920, 1080)
    image = _read("char_inv_open_1080p.png")
    inventory = CharInventory()
    detect = mocker.spy(character, "_find_sort_arrows")
    assert inventory.is_open(image)
    assert inventory.is_open(image.copy())
    assert detect.call_count == 1
    image.fill(0)
    assert not inventory.is_open(image)
    assert detect.call_count == 2


@pytest.mark.parametrize("scale", [0.9, 1.0, 1.1])
def test_hovered_sort_button(scale):
    panel = _read("sort_hover_2036p.webp")
    image = cv2.warpAffine(panel, cv2.getRotationMatrix2D((58, 53), 0, scale), panel.shape[1::-1])
    assert character._find_sort_arrows(image) is not None
    assert character._find_sort_arrows(cv2.flip(image, 1)) is None
