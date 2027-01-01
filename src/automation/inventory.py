import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from queue import Empty, Queue
from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.automation.mouse import Mouse
from src.automation.sort_button import has_sort_button
from src.automation.window import WindowSpec, is_window_foreground
from src.perception import (
    abs_window_to_monitor,
    capture,
    crop,
    get_center,
    identical,
    parse_item_text,
    to_grid,
    tts_items,
    window_to_monitor,
)
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Collection

    from src.item import Item

FAVORITE_MIN_CENTER = 145
FAVORITE_MIN_BLUE_EXCESS = 50
FAVORITE_MIN_EDGE_CONTRAST = 25
JUNK_MAX_INTERIOR = 75
JUNK_MIN_CONTRAST = 70
JUNK_MAX_CHANNEL_SPREAD = 30
JUNK_MIN_ROWS = 9
EMPTY_INTERIOR_MAX = 35
STRIP_HEIGHT = 90
PARALLEL_GRID_PIXELS = 1_000_000
_BRIGHTNESS_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="Brightness")


def named_region(name: str) -> tuple[int, int, int, int]:
    x, y, width, height = map(int, getattr(get_ui_coordinates().roi, name))
    return x, y, width, height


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
        return named_region(f"slots_{rows}x{columns}")

    def rectangles(self) -> list[tuple[int, int, int, int]]:
        return to_grid(self.bounds(), *self.value)

    def centers(self) -> list[tuple[int, int]]:
        return [get_center(rect) for rect in self.rectangles()]


class Inventory:
    menu_name: str
    grid: SlotGrid
    sort_icon: str

    def __init__(self) -> None:
        self.window = WindowSpec(get_settings().advanced_options.process_name)

    def is_open(self, img: np.ndarray | None = None) -> bool:
        bounds = named_region(self.sort_icon)
        return has_sort_button(capture(force_new=True, region=bounds) if img is None else crop(img, bounds))

    def get_item_slots(self, img: np.ndarray | None = None) -> tuple[list[ItemSlot], list[ItemSlot]]:
        bounds = self.grid.bounds()
        grid = capture(region=bounds) if img is None else crop(img, bounds)
        return self.classify(grid)

    def classify(
        self,
        grid: np.ndarray,
        *,
        capacity_only: bool = False,
        previous: np.ndarray | None = None,
        empty_centers: Collection[tuple[int, int]] = (),
    ) -> tuple[list[ItemSlot], list[ItemSlot]]:
        x, y, _, _ = self.grid.bounds()
        values = _brightness(grid)
        fx, fy, fw, fh = named_region("rel_fav_flag")
        slots: list[tuple[ItemSlot, bool]] = []
        for rect in self.grid.rectangles():
            sx, sy, sw, sh = rect
            local = (sx - x, sy - y, sw, sh)
            slot = ItemSlot(center=get_center(rect))
            region = crop(grid, local)
            if previous is not None and slot.center in empty_centers and identical(region, crop(previous, local)):
                slots.append((slot, False))
                continue
            value = crop(values, local)
            slot.is_fav = _has_favorite_flag(region, fx, fy, fw, fh)
            # Leave out the hover outline, which brightens empty slots.
            inset = sw // 8
            interior = value[inset:-inset, inset:-inset]
            brightness = cv2.mean(interior)[0]
            occupied = slot.is_fav or brightness > EMPTY_INTERIOR_MAX
            slots.append((slot, occupied))
            if not slot.is_fav and brightness < JUNK_MAX_INTERIOR and not (capacity_only and occupied):
                slot.is_junk = cv2.minMaxLoc(interior)[1] > JUNK_MIN_CONTRAST and _has_junk_mark(region)
        return (
            [slot for slot, occupied in slots if occupied or slot.is_junk],
            [slot for slot, occupied in slots if not occupied and not slot.is_junk],
        )

    def hover_item_with_delay(self, item: ItemSlot) -> None:
        Mouse.move(*window_to_monitor(item.center), randomize=15, delay_factor=(2, 3), guard=self.require_foreground)

    def park_pointer(self) -> None:
        Mouse.move(*abs_window_to_monitor((0, 0)), guard=self.require_foreground)

    def require_foreground(self) -> None:
        if not is_window_foreground(self.window):
            raise InterruptedError

    def at_slot(self, slot: ItemSlot) -> bool:
        rows, columns = self.grid.value
        _, _, width, height = self.grid.bounds()
        x, y = map(int, window_to_monitor(slot.center))
        pointer_x, pointer_y = Mouse.get_position()
        return (
            is_window_foreground(self.window)
            and 2 * abs(pointer_x - x) <= width // columns
            and 2 * abs(pointer_y - y) <= height // rows
        )

    def require_slot(self, slot: ItemSlot) -> None:
        if not self.at_slot(slot):
            raise InterruptedError

    def read_slot(self, slot: ItemSlot) -> Item | None:
        target = window_to_monitor(slot.center)
        lines = self._hover_text(target)
        first = parse_item_text(lines)
        if first is None:
            return None
        self.require_slot(slot)
        # TTS carries no slot id. Require a second matching hover after leaving the grid.
        Mouse.move_direct(*abs_window_to_monitor((0, 0)))
        time.sleep(0.02)
        confirmation = self._hover_text(target)
        if (confirmation != lines and parse_item_text(confirmation) != first) or not self.at_slot(slot):
            raise InterruptedError
        return first

    def _hover_text(self, target: np.ndarray) -> list[str]:
        try:
            return self._wait_for_item(target, 0.12)
        except Empty:
            # The game can miss a short excursion outside the grid at low frame rates.
            if not is_window_foreground(self.window) or not Mouse.at(*target):
                raise InterruptedError from None
            Mouse.move_direct(*abs_window_to_monitor((0, 0)))
            time.sleep(0.08)
            try:
                return self._wait_for_item(target, 0.8)
            except Empty as exc:
                raise InterruptedError from exc

    def _wait_for_item(self, target: np.ndarray, timeout: float) -> list[str]:
        messages: Queue[list[str]] = Queue()
        if not is_window_foreground(self.window):
            raise InterruptedError
        tts_items.subscribe(messages.put)
        try:
            Mouse.move_direct(*target)
            lines = messages.get(timeout=timeout)
        finally:
            tts_items.unsubscribe(messages.put)
        if not messages.empty() or not is_window_foreground(self.window) or not Mouse.at(*target):
            raise InterruptedError
        return lines


@lru_cache
def _stroke_samples(height: int, width: int) -> tuple[np.ndarray, np.ndarray]:
    # The tips can be covered by tempering and hover decorations.
    rows = np.linspace(0.30, 0.70, 11)[:, None]
    columns = 1 - rows + np.array([-0.16, -0.03, 0, 0.03, 0.16])
    return np.rint(rows * (height - 1)).astype(int), np.rint(columns * (width - 1)).astype(int)


def _has_junk_mark(slot: np.ndarray) -> bool:
    y, x = _stroke_samples(*slot.shape[:2])
    samples = slot[y, x, :3].astype(np.int16)
    stroke = samples[:, 1:4]
    background = np.maximum(samples[:, 0], samples[:, 4]).max(axis=1)
    # Bones and weapons can run along the same diagonal. The slash is nearly gray.
    dimmest = stroke.min(axis=2)
    neutral = stroke.max(axis=2) - dimmest < JUNK_MAX_CHANNEL_SPREAD
    bright = dimmest > background[:, None] + JUNK_MIN_CONTRAST
    return int(np.count_nonzero((neutral & bright).any(axis=1))) >= JUNK_MIN_ROWS


def _has_favorite_flag(slot: np.ndarray, x: int, y: int, width: int, height: int) -> bool:
    inset = width // 4
    center = slot[y : y + height, x + inset : x + width - inset]
    blue, green, red, _ = cv2.mean(center)
    if min(blue, green, red) < FAVORITE_MIN_CENTER:
        return False

    # The hover outline covers the bookmark's top and left edges. Its right edge and blue tip stay visible.
    right = slot[y + height // 3 : y + height, x + width - inset : 2 * x + width]
    tip = slot[y + height : y + 2 * height, x : x + width]
    threshold = max(FAVORITE_MIN_BLUE_EXCESS, blue - red + FAVORITE_MIN_EDGE_CONTRAST)
    return _peak_blue_excess(right, axis=0) >= threshold and _peak_blue_excess(tip, axis=1) >= threshold


def _peak_blue_excess(pixels: np.ndarray, *, axis: int) -> float:
    excess = np.subtract(pixels[:, :, 0], pixels[:, :, 2], dtype=np.int16)
    return float(excess.mean(axis=axis).max())


def _brightness(grid: np.ndarray) -> np.ndarray:
    values = np.empty(grid.shape[:2], np.uint8)

    def convert(start: int) -> None:
        for y in range(start, min(start + 2 * STRIP_HEIGHT, len(grid)), STRIP_HEIGHT):
            strip = grid[y : y + STRIP_HEIGHT]
            cv2.extractChannel(cv2.cvtColor(strip, cv2.COLOR_BGR2HSV), 2, values[y : y + STRIP_HEIGHT])

    starts = range(0, len(grid), 2 * STRIP_HEIGHT)
    if values.size >= PARALLEL_GRID_PIXELS:
        list(_BRIGHTNESS_POOL.map(convert, starts))
    else:
        for start in starts:
            convert(start)
    return values


class TransferGrid:
    def __init__(self, inventory: Inventory, *, capacity_only: bool) -> None:
        self.inventory = inventory
        self.capacity_only = capacity_only
        self.previous: np.ndarray | None = None
        self.empty: set[tuple[int, int]] = set()
        self.occupied: list[ItemSlot] = []

    def scan(self, grid: np.ndarray | None = None) -> list[ItemSlot]:
        if grid is None:
            grid = capture(force_new=True, region=self.inventory.grid.bounds())
        if self.previous is None or not identical(grid, self.previous):
            self.occupied, empty = self.inventory.classify(
                grid, capacity_only=self.capacity_only, previous=self.previous, empty_centers=self.empty
            )
            self.empty = {item.center for item in empty}
            self.previous = grid
        return self.occupied
