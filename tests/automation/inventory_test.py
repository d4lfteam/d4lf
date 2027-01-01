import cv2
import numpy as np
import pytest
from d4lf_pixels import brightness

from src.automation import CharInventory, Stash
from src.automation.inventory import ItemSlot, TransferGrid, _interiors
from src.perception import crop
from src.settings import BASE_DIR
from src.tools.replay.common import game_resolution

DATA = BASE_DIR / "tests/assets/ui"


def _read(name: str) -> np.ndarray:
    image = cv2.imread(str(DATA / name))
    assert image is not None
    return image


@pytest.mark.parametrize("channels", [3, 4])
def test_slot_statistics_match_hsv_for_padded_readonly_frames(channels):
    grid = _read("stash_grid_1080p.webp")
    if channels == 4:
        grid = cv2.cvtColor(grid, cv2.COLOR_BGR2BGRA)
    with game_resolution("1920x1080"):
        slots = Stash().grid
        x, y, _, _ = slots.bounds()
        boxes = _interiors(slots.rectangles(), x, y)
        padded = cv2.copyMakeBorder(grid, 0, 0, 0, 7, cv2.BORDER_CONSTANT)[:, : grid.shape[1]]
        padded.flags.writeable = False
        value = cv2.cvtColor(padded, cv2.COLOR_BGR2HSV)[:, :, 2]
        expected = [(area.sum(), area.max()) for box in boxes if (area := crop(value, box.tolist())).size]
        np.testing.assert_array_equal(brightness(padded, boxes), expected)


@pytest.mark.parametrize("box", [[-1, 0, 1, 1], [0, 0, 2, 1], [0, 0, 1, 0]])
def test_brightness_rejects_invalid_interiors(box):
    with pytest.raises(ValueError, match="Invalid slot"):
        brightness(np.zeros((1, 1, 4), np.uint8), np.array([box], np.int32))


@pytest.mark.parametrize(("name", "count"), [("inventory_2036p.webp", 3), ("inventory_keys_2036p.webp", 22)])
def test_capacity_keeps_dark_junk_and_favorites(name, count):
    with game_resolution("3840x2036"):
        inventory = CharInventory()
        frame = _read(name)
        occupied, empty = inventory.get_item_slots(frame)
        scanner = TransferGrid(inventory, capacity_only=True)
        result = scanner.scan(crop(frame, inventory.grid.bounds()))
        assert len(result) == count
        assert [slot.center for slot in result] == [slot.center for slot in occupied]
        assert scanner.empty == {slot.center for slot in empty}


def test_transfer_reuses_exact_pixels_and_rescans_changed_cells(mocker):
    with game_resolution("1920x1080"):
        stash = Stash()
        scanner = TransferGrid(stash, capacity_only=False)
        empty = _read("stash_empty_1080p.webp")
        updated = empty.copy()
        updated[:98, :62] = 55
        capture = mocker.patch("src.automation.inventory.capture", side_effect=[empty, empty.copy(), updated])
        flag = mocker.patch("src.automation.inventory._has_favorite_flag", return_value=False)
        assert not scanner.scan()
        assert not scanner.scan()
        assert scanner.scan() == [ItemSlot(stash.grid.centers()[0])]
        assert flag.call_count == 51
        assert capture.call_args_list == [mocker.call(force_new=True, region=stash.grid.bounds())] * 3


def test_hover_outline_does_not_fill_an_empty_slot():
    with game_resolution("1920x1080"):
        stash = Stash()
        grid = _read("stash_empty_1080p.webp")
        cv2.rectangle(grid, (1, 1), (60, 96), (215, 230, 255), 3)
        assert not stash.classify(grid)[0]


@pytest.mark.parametrize("resolution", ["1280x720", "1920x1080", "1920x1200", "2560x1440"])
def test_favorite_bookmark_and_bright_unmarked_corner(resolution):
    with game_resolution(resolution):
        stash = Stash()
        x, y, width, height = stash.grid.bounds()
        grid = np.full((height, width, 3), 90, np.uint8)
        corners = _read(f"stash_flags_{resolution.split('x')[1]}p.png")
        normal, hovered = np.vsplit(corners, 2)
        favorite, unmarked = np.hsplit(normal, 2)
        hovered_favorite, hovered_unmarked = np.hsplit(hovered, 2)
        rows, columns = favorite.shape[:2]
        rectangles = stash.grid.rectangles()
        for index, corner in ((0, favorite), (9, unmarked), (34, hovered_unmarked), (49, hovered_favorite)):
            left, top, _, _ = rectangles[index]
            grid[top - y : top - y + rows, left - x : left - x + columns] = corner

        centers = stash.grid.centers()
        for frame in (grid, cv2.cvtColor(grid, cv2.COLOR_BGR2BGRA)):
            occupied, empty = stash.classify(frame)
            assert not empty
            assert [slot.center for slot in occupied if slot.is_fav] == [centers[0], centers[49]]


def test_junk_mark_is_found_behind_the_tempering_icon():
    with game_resolution("3840x2036"):
        inventory = CharInventory()
        x, y, width, height = inventory.grid.bounds()
        grid = np.zeros((height, width, 4), np.uint8)
        left, top, columns, rows = inventory.grid.rectangles()[0]
        slot = cv2.cvtColor(_read("junk_tempered_2036p.png"), cv2.COLOR_BGR2BGRA)
        grid[top - y : top - y + rows, left - x : left - x + columns] = slot

        occupied, _ = inventory.classify(grid)

        assert [slot.is_junk for slot in occupied] == [True]


@pytest.mark.parametrize("brightness", [1.0, 1.15])
def test_hovered_stash_junk(brightness):
    with game_resolution("3840x2036"):
        stash = Stash()
        x, y, width, height = stash.grid.bounds()
        grid = np.zeros((height, width, 3), np.uint8)
        left, top, columns, rows = stash.grid.rectangles()[49]
        slot = _read("junk_hover_2036p.webp")
        grid[top - y : top - y + rows, left - x : left - x + columns] = cv2.convertScaleAbs(slot, alpha=brightness)
        occupied, _ = stash.classify(grid)
        assert occupied == [ItemSlot(stash.grid.centers()[49], is_junk=True)]


@pytest.mark.parametrize("name", ["stash_grid_1080p.webp", "stash_full_1080p.webp"])
def test_diagonal_items_are_not_junk(name):
    with game_resolution("1920x1080"):
        occupied, _ = Stash().classify(_read(name))
        assert not any(slot.is_junk for slot in occupied)
