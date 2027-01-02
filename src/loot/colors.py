import logging
import time
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING

from src import automation
from src.game_data import ItemType, is_consumable, is_non_sigil_mapping, is_socketable
from src.item import Item, SeasonalAttribute
from src.perception import tts_marks
from src.settings import MoveItemsType, get_settings
from src.settings.hotkeys import press, release, send

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable

    from src.automation import Inventory, ItemSlot

LOGGER = logging.getLogger(__name__)
ACCENT_BLUE = "#56B4E9"


@dataclass(frozen=True, slots=True)
class FilterColors:
    matched: str
    no_match: str
    codex_upgrade: str
    unhandled: str
    missing: str


FILTER_COLORS_DEFAULT = FilterColors("#23fc5d", "#fc2323", "#fca503", "#00b3b3", "#8b2e2e")
FILTER_COLORS_COLORBLIND = FilterColors(ACCENT_BLUE, "#D55E00", "#E69F00", "#CC79A7", "#8a4b1e")


def get_filter_colors() -> FilterColors:
    return FILTER_COLORS_COLORBLIND if get_settings().general.colorblind_mode else FILTER_COLORS_DEFAULT


def visible_missing_affixes(missing_affixes: list[str]) -> list[str]:
    return missing_affixes[: get_settings().advanced_options.max_missing_affixes_shown]


def is_ignored_item(item_descr: Item) -> bool:
    if item_descr.item_type == ItemType.EscalationSigil:
        return get_settings().general.ignore_escalation_sigils
    return (
        is_consumable(item_descr.item_type)
        or is_non_sigil_mapping(item_descr.item_type)
        or is_socketable(item_descr.item_type)
        or item_descr.item_type in {ItemType.Material, ItemType.Cache, ItemType.Cosmetic, ItemType.LairBossKey}
        or item_descr.seasonal_attribute == SeasonalAttribute.sanctified
    )


def reset_canvas(root: tk.Tk | tk.Toplevel, canvas: tk.Canvas) -> None:
    canvas.delete("all")
    canvas.config(height=0, width=0)
    root.geometry("0x0+0+0")
    root.update_idletasks()
    root.update()


def _cycle_mark(guard: Callable[[], None], name: str | None, expected: MoveItemsType, timeout: float) -> None:
    confirmed = Event()

    def on_mark(mark: tuple[str, MoveItemsType]) -> None:
        if mark == (name, expected):
            confirmed.set()

    tts_marks.subscribe(on_mark)
    try:
        guard()
        send("space")
        confirmed.wait(timeout)
    finally:
        tts_marks.unsubscribe(on_mark)


def mark_as_junk(guard: Callable[[], None], name: str | None) -> None:
    _cycle_mark(guard, name, MoveItemsType.junk, 0.13)


def mark_as_favorite(guard: Callable[[], None], name: str | None) -> None:
    LOGGER.info("Mark as favorite")
    _cycle_mark(guard, name, MoveItemsType.junk, 0.17)
    _cycle_mark(guard, name, MoveItemsType.favorites, 0.13)


def reset_item_status(occupied: list[ItemSlot], inv: Inventory) -> None:
    marked = [slot for slot in occupied if slot.is_fav or slot.is_junk]
    for item_slot in marked:
        inv.hover_item_with_delay(item_slot)
        inv.require_slot(item_slot)
        send("space")
        if item_slot.is_junk:
            time.sleep(0.15)
            inv.require_slot(item_slot)
            send("space")
        time.sleep(0.15)
    if marked:
        inv.park_pointer()


def drop_item_from_inventory(guard: Callable[[], None]) -> None:
    guard()
    press("ctrl")
    try:
        time.sleep(0.03)
        guard()
        automation.click_pointer("left")
        time.sleep(0.03)
    finally:
        release("ctrl")
    time.sleep(0.10)
