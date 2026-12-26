import cv2
import pytest

from src.automation import CharInventory, character
from src.perception import crop, update_window_position
from src.settings import BASE_DIR, get_ui_coordinates

BASE_PATH = BASE_DIR / "tests/assets/ui"


def test_character_inventory_uses_character_menu_name(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.automation.character.get_settings", type("S", (), {"char": type("C", (), {"inventory": "i"})()})
    )
    inventory = CharInventory()
    assert inventory.menu_name == "Char_Inventory"
    assert inventory.open_hotkey == "i"


@pytest.mark.parametrize(
    ("img_res", "input_img"),
    [
        ((1920, 1080), f"{BASE_PATH}/char_inv_open_1080p.png"),
        ((2560, 1440), f"{BASE_PATH}/char_inv_open_1440p.png"),
        ((3440, 1440), f"{BASE_PATH}/char_inv_open_1440p_wide.png"),
        ((5120, 1440), f"{BASE_PATH}/char_inv_open_1440p_ultra_wide.png"),
        ((3840, 2160), f"{BASE_PATH}/char_inv_open_2160p.png"),
    ],
)
def test_character_inventory_detects_open_inventory(img_res, input_img) -> None:
    update_window_position(0, 0, *img_res)
    image = cv2.imread(input_img)

    assert CharInventory().is_open(image)


@pytest.mark.parametrize(
    ("img_res", "input_img", "occupied", "junk", "fav"),
    [
        ((1920, 1080), f"{BASE_PATH}/char_inventory_fav_junk_1080p.png", 13, 2, 7),
        ((1920, 1080), f"{BASE_PATH}/char_inventory_fav_junk_1080p_2.png", 31, 18, 3),
        ((3440, 1440), f"{BASE_PATH}/char_inv_open_1440p_wide.png", 12, 0, 0),
    ],
)
def test_character_inventory_classifies_item_slots(img_res, input_img, occupied, junk, fav) -> None:
    update_window_position(0, 0, *img_res)
    image = cv2.imread(input_img)
    if image is None:
        pytest.fail(f"Unable to load test image: {input_img}")

    occupied_slots, _ = CharInventory().get_item_slots(image)

    assert len(occupied_slots) == occupied
    assert sum(slot.is_junk for slot in occupied_slots) == junk
    assert sum(slot.is_fav for slot in occupied_slots) == fav


def test_live_grid_and_icon_captures_keep_window_coordinates(mocker) -> None:
    update_window_position(0, 0, 1920, 1080)
    image = cv2.imread(f"{BASE_PATH}/char_inventory_fav_junk_1080p.png")
    assert image is not None
    frame = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    inventory = CharInventory()
    grab = mocker.patch(
        "src.perception.capture.core.Cam.grab", side_effect=lambda *, region, **_kwargs: crop(frame, region)
    )
    assert inventory.get_item_slots() == inventory.get_item_slots(image)
    assert grab.call_args.kwargs["region"] == inventory.grid.bounds()
    image = cv2.imread(f"{BASE_PATH}/char_inv_open_1080p.png")
    assert image is not None
    frame = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    query = inventory.is_open_search_args
    actual = query.detect()
    assert actual.success
    query.ref = actual.matches[0].name
    assert actual.matches[0].region == query.detect(image).matches[0].region
    assert grab.call_args.kwargs["region"] == tuple(get_ui_coordinates().roi.sort_icon)


def test_open_icon_revalidates_changed_pixels(mocker) -> None:
    update_window_position(0, 0, 1920, 1080)
    image = cv2.imread(f"{BASE_PATH}/char_inv_open_1080p.png")
    assert image is not None
    inventory = CharInventory()
    with_search = mocker.spy(character, "search")
    assert inventory.is_open(image)
    assert inventory.is_open(image.copy())
    assert with_search.call_count == 1
    image.fill(0)
    assert not inventory.is_open(image)
    assert with_search.call_count == 2
