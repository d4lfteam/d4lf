import cv2
import numpy as np
import pytest

from src.automation import CharInventory, Stash
from src.automation.inventory import ItemSlot, SlotGrid, TransferGrid, _brightness
from src.perception import crop
from src.settings import BASE_DIR
from src.tools.replay.common import game_resolution

DATA = BASE_DIR / "tests/assets/ui"


def test_item_slot_defaults_are_unmarked() -> None:
    slot = ItemSlot((2, 4))
    assert not slot.is_fav
    assert not slot.is_junk


def test_slot_centers_cover_each_grid() -> None:
    assert len(SlotGrid.CHARACTER.centers()) == 33
    assert len(SlotGrid.STASH.centers()) == 50
    assert len(SlotGrid.VENDOR.centers()) == 8


@pytest.mark.parametrize("scale", [1, 2])
def test_strip_brightness_matches_full_conversion_including_last_strip(scale):
    grid = cv2.imread(str(DATA / "stash_grid_1080p.webp"))
    assert grid is not None
    bgra = cv2.cvtColor(cv2.resize(grid, None, fx=scale, fy=scale), cv2.COLOR_BGR2BGRA)
    assert np.array_equal(_brightness(bgra), cv2.cvtColor(bgra, cv2.COLOR_BGR2HSV)[:, :, 2])


def test_capacity_keeps_dark_junk_and_favorites():
    with game_resolution("1920x1080"):
        inventory = CharInventory()
        frame = cv2.imread(str(DATA / "char_inventory_fav_junk_1080p_2.png"))
        assert frame is not None
        occupied, empty = inventory.get_item_slots(frame)
        scanner = TransferGrid(inventory, capacity_only=True)
        result = scanner.scan(crop(frame, inventory.grid.bounds()))
        assert len(result) == 31
        assert [slot.center for slot in result] == [slot.center for slot in occupied]
        assert scanner.empty == {slot.center for slot in empty}


def test_transfer_reuses_exact_pixels_and_rescans_changed_cells(mocker):
    with game_resolution("1920x1080"):
        stash = Stash()
        scanner = TransferGrid(stash, capacity_only=False)
        empty = cv2.imread(str(DATA / "stash_empty_1080p.webp"))
        assert empty is not None
        updated = empty.copy()
        updated[:98, :62] = 55
        capture = mocker.patch("src.automation.inventory.capture", side_effect=[empty, empty.copy(), updated])
        match = mocker.patch(
            "src.automation.inventory.match_grayscale_regions",
            side_effect=lambda _, regions, _threshold: [False] * len(regions),
        )
        assert not scanner.scan()
        assert not scanner.scan()
        assert scanner.scan() == [ItemSlot(stash.grid.centers()[0])]
        assert [len(call.args[1]) for call in match.call_args_list] == [50, 1]
        assert capture.call_args_list == [mocker.call(force_new=True, region=stash.grid.bounds())] * 3


def test_hover_outline_does_not_fill_an_empty_slot():
    with game_resolution("1920x1080"):
        stash = Stash()
        grid = cv2.imread(str(DATA / "stash_empty_1080p.webp"))
        assert grid is not None
        cv2.rectangle(grid, (1, 1), (60, 96), (215, 230, 255), 3)
        assert not stash.classify(grid)[0]


@pytest.mark.parametrize("resolution", ["1280x720", "1920x1080", "1920x1200", "2560x1440"])
def test_favorite_bookmark_and_bright_unmarked_corner(resolution):
    with game_resolution(resolution):
        stash = Stash()
        x, y, width, height = stash.grid.bounds()
        grid = np.full((height, width, 3), 90, np.uint8)
        corners = cv2.imread(str(DATA / f"stash_flags_{resolution.split('x')[1]}p.png"))
        assert corners is not None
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
