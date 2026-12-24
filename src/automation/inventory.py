from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

import cv2

if TYPE_CHECKING:
    import numpy as np

from src.automation.menu import Menu
from src.automation.mouse import Mouse
from src.perception import capture, crop, get_center, match_grayscale_regions, to_grid, window_to_monitor
from src.settings import get_ui_coordinates

FAVORITE_FLAG_MIN_MEAN_VALUE = 212
JUNK_MAX_MEAN_VALUE = 75
OCCUPIED_MIN_MEAN_VALUE = 37


@dataclass
class ItemSlot:
    center: tuple[int, int]
    is_fav: bool = False
    is_junk: bool = False


class SlotGrid(Enum):
    CHARACTER = (3, 11)
    STASH = (5, 10)
    VENDOR = (8, 1)

    def bounds(self) -> tuple[int, int, int, int]:
        rows, columns = self.value
        roi = getattr(get_ui_coordinates().roi, f"slots_{rows}x{columns}")
        x, y, width, height = map(int, roi)
        return x, y, width, height

    def rectangles(self) -> list[tuple[int, int, int, int]]:
        return to_grid(self.bounds(), *self.value)

    def centers(self) -> list[tuple[int, int]]:
        return [get_center(rect) for rect in self.rectangles()]


class Inventory(Menu):
    grid: SlotGrid
    junk_template: str

    def get_item_slots(self, img: np.ndarray | None = None) -> tuple[list[ItemSlot], list[ItemSlot]]:
        bounds = self.grid.bounds()
        grid = capture(region=bounds) if img is None else crop(img, bounds)
        values = cv2.extractChannel(cv2.cvtColor(grid, cv2.COLOR_BGR2HSV), 2)
        x, y, width, height = map(int, get_ui_coordinates().roi.rel_fav_flag)
        fav_roi = (x, y, width, height)
        slots: list[tuple[ItemSlot, bool]] = []
        candidates: list[ItemSlot] = []
        regions: list[np.ndarray] = []
        for slot_roi in self.grid.rectangles():
            sx, sy, sw, sh = slot_roi
            local = (sx - bounds[0], sy - bounds[1], sw, sh)
            value = crop(values, local)
            favorite = cv2.mean(crop(value, fav_roi))[0] > FAVORITE_FLAG_MIN_MEAN_VALUE
            slot = ItemSlot(center=get_center(slot_roi), is_fav=favorite)
            if favorite:
                slots.append((slot, True))
                continue
            brightness = cv2.mean(value)[0]
            slots.append((slot, brightness > OCCUPIED_MIN_MEAN_VALUE))
            if brightness < JUNK_MAX_MEAN_VALUE:
                candidates.append(slot)
                regions.append(crop(grid, local))

        if candidates:
            for slot, junk in zip(candidates, match_grayscale_regions(self.junk_template, regions, 0.65), strict=True):
                slot.is_junk = junk

        occupied_slots = []
        empty_slots = []
        for slot, occupied in slots:
            if occupied or slot.is_junk:
                occupied_slots.append(slot)
            else:
                empty_slots.append(slot)
        return occupied_slots, empty_slots

    def hover_item(self, item: ItemSlot) -> None:
        Mouse.move(*window_to_monitor(item.center), randomize=15)

    def hover_item_with_delay(self, item: ItemSlot, delay_factor: tuple[float, float] = (2, 3)) -> None:
        Mouse.move(*window_to_monitor(item.center), randomize=15, delay_factor=delay_factor)
