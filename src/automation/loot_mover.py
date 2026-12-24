import logging
import time
from dataclasses import dataclass

from src.automation.character import CharInventory
from src.automation.inventory import ItemSlot, TransferGrid
from src.automation.mouse import Mouse
from src.automation.stash import Stash
from src.automation.window import is_window_foreground
from src.perception import abs_window_to_monitor, game_window_roi, window_to_monitor
from src.settings import MoveItemsType, get_settings

LOGGER = logging.getLogger(__name__)
MAX_BATCH = 8
SETTLE_TIMEOUT = 1.25
SLOW_RESPONSE = 0.20
POLL_INTERVAL = 0.018
type Center = tuple[int, int]


def _mark(slot: ItemSlot) -> MoveItemsType:
    if slot.is_fav:
        return MoveItemsType.favorites
    if slot.is_junk:
        return MoveItemsType.junk
    return MoveItemsType.unmarked


@dataclass
class State:
    source: dict[Center, MoveItemsType]
    empty: set[Center]

    def moved(self, after: State, targets: list[Center]) -> set[Center] | None:
        removed = self.source.keys() - after.source.keys()
        if not removed.issubset(targets) or not after.source.items() <= self.source.items():
            return None
        if not after.empty <= self.empty or len(self.empty - after.empty) != len(removed):
            return None
        return removed


class Transfer:
    def __init__(self, *, deposit: bool) -> None:
        self.stash = Stash()
        inventory = CharInventory()
        self.deposit = deposit
        self.source = TransferGrid(inventory if deposit else self.stash, capacity_only=False)
        self.destination = TransferGrid(self.stash if deposit else inventory, capacity_only=True)
        self.window = game_window_roi()
        self.batch_size = MAX_BATCH
        self.dwell = 0.025

    def foreground(self) -> bool:
        return is_window_foreground(self.stash.window) and game_window_roi() == self.window

    def read(self) -> State:
        items = self.source.scan()
        self.destination.scan()
        return State({item.center: _mark(item) for item in items}, self.destination.empty)

    def observe(self, tab: int, before: State | None = None, targets: list[Center] | None = None) -> State | None:
        previous = None
        start = time.monotonic()
        stable = None
        while time.monotonic() - start < SETTLE_TIMEOUT:
            if not self.foreground() or self.stash.active_tab() != tab:
                return None
            current = self.read()
            stable = current if previous == current else None
            if stable is not None and (
                before is None or targets is None or before.moved(stable, targets) == set(targets)
            ):
                if time.monotonic() - start > SLOW_RESPONSE:
                    self.slow_down()
                elif before is not None:
                    self.batch_size = min(MAX_BATCH, self.batch_size * 2)
                return stable
            previous = current
            time.sleep(POLL_INTERVAL)
        return stable

    def slow_down(self) -> None:
        self.batch_size = max(1, self.batch_size // 2)
        self.dwell = min(0.10, self.dwell * 2)

    def click(self, tab: int, point: Center) -> bool:
        if not self.foreground():
            return False
        target = window_to_monitor(point)
        Mouse.move_direct(*target)
        start = time.monotonic()
        if self.stash.active_tab() != tab:
            return False
        time.sleep(max(0, self.dwell - (time.monotonic() - start)))
        if not self.foreground() or not Mouse.at(*target):
            return False
        Mouse.click("right")
        return True

    def park(self) -> None:
        # Give the game a frame to clear the last slot's hover outline.
        for offset in (-30, 0):
            time.sleep(POLL_INTERVAL)
            if self.foreground():
                Mouse.move_direct(*abs_window_to_monitor((offset, 0)))

    def send(self, tab: int, before: State, targets: list[Center]) -> State | None:
        for point in targets:
            if not self.click(tab, point):
                return None
        self.park()
        return self.observe(tab, before, targets)

    def batch(self, tab: int, before: State, targets: list[Center]) -> State | None:
        after = self.send(tab, before, targets)
        if after is None:
            return None
        moved = before.moved(after, targets)
        if moved is None:
            return None
        if len(moved) == len(targets):
            return after
        self.slow_down()
        for point in targets:
            if point in moved:
                continue
            # Never retry against an unconfirmed source or a changed destination.
            if self.observe(tab) != after:
                return None
            retry = self.send(tab, after, [point])
            if retry is None or after.moved(retry, [point]) != {point}:
                return None
            after = retry
        return after

    def run(self) -> None:
        settings = get_settings().general
        types = settings.move_to_stash_item_type if self.deposit else settings.move_to_inv_item_type
        if not self.foreground() or not self.stash.is_open():
            LOGGER.error("Moving items requires an open stash in the foreground")
            return
        if self.deposit:
            if not any(_mark(item) in types for item in self.source.scan()):
                return
        else:
            self.destination.scan()
            if not self.destination.empty:
                return
        for tab in settings.check_chest_tabs:
            if not self.foreground() or not self.stash.switch_to_tab(tab):
                LOGGER.warning("Stopped before switching to stash tab %s", tab)
                return
            state = self.observe(tab)
            while state is not None:
                eligible = [p for p, mark in state.source.items() if mark in types]
                if (self.deposit and not eligible) or (not self.deposit and not state.empty):
                    return
                if not eligible or not state.empty:
                    break
                targets = eligible[: min(self.batch_size, len(state.empty))]
                state = self.batch(tab, state, targets)
            if state is None:
                LOGGER.warning("Stopped transfer on tab %s because the move could not be verified", tab)
                return


def move_items_to_stash() -> None:
    LOGGER.info("Move inventory items to stash")
    Transfer(deposit=True).run()


def move_items_to_inventory() -> None:
    LOGGER.info("Move stash items to inventory")
    Transfer(deposit=False).run()
