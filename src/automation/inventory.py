from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

from src.automation.menu import Menu
from src.automation.mouse import Mouse
from src.perception import SearchConfig, capture, crop, get_center, search, to_grid, window_to_monitor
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

    def rectangles(self) -> list[tuple[int, int, int, int]]:
        rows, columns = self.value
        roi = getattr(get_ui_coordinates().roi, f"slots_{rows}x{columns}")
        x, y, width, height = map(int, roi)
        return to_grid((x, y, width, height), rows, columns)

    def centers(self) -> list[tuple[int, int]]:
        return [get_center(rect) for rect in self.rectangles()]


class Inventory(Menu):
    grid: SlotGrid
    junk_template: str

    def get_item_slots(self, img: np.ndarray | None = None) -> tuple[list[ItemSlot], list[ItemSlot]]:
        if img is None:
            img = capture()
        x, y, width, height = map(int, get_ui_coordinates().roi.rel_fav_flag)
        fav_roi = (x, y, width, height)
        junk_config = SearchConfig(threshold=0.65, use_grayscale=True)
        occupied_slots = []
        empty_slots = []

        for slot_roi in self.grid.rectangles():
            item_slot = ItemSlot(center=get_center(slot_roi))
            slot_img = crop(img, slot_roi)

            hsv_img = cv2.cvtColor(slot_img, cv2.COLOR_BGR2HSV)
            mean_value_overall = np.mean(hsv_img[:, :, 2])
            fav_flag_crop = crop(hsv_img, fav_roi)
            mean_value_fav = cv2.mean(fav_flag_crop)[2]

            if mean_value_fav > FAVORITE_FLAG_MIN_MEAN_VALUE:
                item_slot.is_fav = True
                occupied_slots.append(item_slot)
            elif mean_value_overall < JUNK_MAX_MEAN_VALUE and search(self.junk_template, slot_img, junk_config).success:
                item_slot.is_junk = True
                occupied_slots.append(item_slot)
            elif mean_value_overall > OCCUPIED_MIN_MEAN_VALUE:
                occupied_slots.append(item_slot)
            else:
                empty_slots.append(item_slot)

        return occupied_slots, empty_slots

    def hover_item(self, item: ItemSlot) -> None:
        Mouse.move(*window_to_monitor(item.center), randomize=15)

    def hover_item_with_delay(self, item: ItemSlot, delay_factor: tuple[float, float] = (2, 3)) -> None:
        Mouse.move(*window_to_monitor(item.center), randomize=15, delay_factor=delay_factor)
