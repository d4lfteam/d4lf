import logging
import tkinter as tk
from dataclasses import dataclass
from functools import lru_cache
from time import monotonic
from tkinter.font import Font
from typing import TYPE_CHECKING, Literal, override

import src.perception
from src.automation import SlotGrid, pointer_position
from src.game_data import GameCatalog, ItemRarity
from src.item import ASPECT_UPGRADES_LABEL, MYTHICS_ALWAYS_KEPT_LABEL, FilterResult, Item, MatchedFilter
from src.item.filter import Filter
from src.loot.colors import FilterColors, get_filter_colors, is_ignored_item
from src.loot.vision_mode import VisionMode, create_on_ui_thread
from src.perception import capture, monitor_to_window, save_diagnostic
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Iterable

    from src.item.filter import FilterEvaluator

LOGGER = logging.getLogger(__name__)

type ColoredLine = tuple[str, str]
type Slot = tuple[int, int, int, int]
type FastVisionTask = tuple[Literal["clear"]] | tuple[Literal["text"], list[ColoredLine], Slot | None]


def hovered_slot() -> Slot | None:
    px, py = monitor_to_window(pointer_position())
    for grid in (SlotGrid.CHARACTER, SlotGrid.STASH):
        for x, y, width, height in grid.rectangles():
            if x <= px < x + width and y <= py < y + height:
                return x, y, width, height
    return None


@dataclass(frozen=True)
class FeedbackStyle:
    colors: FilterColors
    missing_limit: int

    @classmethod
    def current(cls) -> FeedbackStyle:
        return cls(get_filter_colors(), get_settings().advanced_options.max_missing_affixes_shown)


class FastDecisions:
    def __init__(self, evaluator: FilterEvaluator) -> None:
        self._rules = evaluator.rules
        self._settings = evaluator.evaluation_settings
        self._catalog = GameCatalog().affix_dict
        self.style = FeedbackStyle.current()

        @lru_cache(maxsize=64)
        def lookup(lines: tuple[str, ...]) -> tuple[Item | None, FilterResult | None]:
            item = src.perception.parse_item_text(list(lines))
            if item is None or is_ignored_item(item):
                return item, None
            return item, evaluator.should_keep(item)

        self.lookup = lookup

    def matches(self, evaluator: FilterEvaluator) -> bool:
        return (
            self._rules is evaluator.rules
            and self._settings == evaluator.evaluation_settings
            and self._catalog is GameCatalog().affix_dict
        )


class FastVisionMode(VisionMode[FastVisionTask]):
    def __init__(self, root: tk.Toplevel, canvas: tk.Canvas) -> None:
        super().__init__(root, canvas)
        self._decisions: FastDecisions | None = None
        self._coordinates = get_ui_coordinates()
        self._last_draw: tuple[list[ColoredLine], tuple[int, ...]] | None = None
        self.textbox: tk.Text | None = None
        self.text_font: Font | None = None
        self.clear_timer_id: str | None = None
        self._geometry: str | None = None

    @override
    def start(self) -> None:
        get_settings().register_change_listener(self._invalidate)
        super().start()

    def _invalidate(self, _keys: frozenset[str]) -> None:
        self._decisions = None
        self._last_draw = None

    def _cancel_timer(self) -> None:
        if self.clear_timer_id is not None:
            self.root.after_cancel(self.clear_timer_id)
            self.clear_timer_id = None

    def clear_textbox(self) -> None:
        self._cancel_timer()
        self._last_draw = None
        if self.textbox is not None:
            self.textbox.place_forget()

    def _prepare_textbox(self) -> tuple[tk.Text, Font]:
        size = get_settings().general.minimum_overlay_font_size
        if self.text_font is None:
            self.text_font = Font(root=self.root, family="Courier New", size=size)
        elif self.text_font.cget("size") != size:
            self.text_font.configure(size=size)
        if self.textbox is None:
            self.textbox = tk.Text(
                self.root, bg="black", wrap=tk.WORD, borderwidth=0, highlightthickness=0, font=self.text_font
            )
        else:
            self.textbox.config(state=tk.NORMAL)
            self.textbox.delete("1.0", tk.END)
        return self.textbox, self.text_font

    @override
    def draw(self, command: FastVisionTask) -> None:
        if command[0] == "clear":
            self.clear_textbox()
        else:
            window = src.perception.game_window_roi()
            geometry = f"{window['width']}x{window['height']}+{window['left']}+{window['top']}"
            if window["width"] and geometry != self._geometry:
                self.root.geometry(geometry)
                self._geometry = geometry
            key = (command[1], self._coordinates.resolution)
            if self._last_draw != key:
                self.insert_colored_lines(command[1])
                self._last_draw = key
            self.refresh_clear_timer(command[2])

    def insert_colored_lines(self, lines: list[ColoredLine]) -> None:
        textbox, font = self._prepare_textbox()
        for text, color in lines:
            textbox.tag_configure(color, foreground=color)
            textbox.insert(tk.END, text + "\n", color)
        textbox.config(state=tk.DISABLED)
        coordinates = get_settings().advanced_options.fast_vision_mode_coordinates
        width, height = get_ui_coordinates().resolution
        x, y = coordinates or (width / 2, height * 2 / 3)
        rows = [row for text, _ in lines for row in text.split("\n")]
        box_width = max(map(font.measure, rows), default=0) + 4
        box_height = (len(rows) + 1) * font.metrics("linespace")
        textbox.place(
            x=max(0, min(x, width - box_width)),
            y=max(0, min(y, height - box_height)),
            width=box_width,
            height=box_height,
        )

    def refresh_clear_timer(self, slot: Slot | None) -> None:
        self._cancel_timer()
        if slot is None:
            self.clear_timer_id = self.root.after(5000, self.clear_textbox)
            return

        x, y, width, height = slot
        deadline = monotonic() + 5

        def check_pointer() -> None:
            self.clear_timer_id = None
            px, py = monitor_to_window(pointer_position())
            if monotonic() >= deadline or not (x <= px < x + width and y <= py < y + height):
                self.clear_textbox()
            else:
                self.clear_timer_id = self.root.after(10, check_pointer)

        self.clear_timer_id = self.root.after(10, check_pointer)

    @override
    def on_tts(self, lines: list[str]) -> None:
        try:
            evaluator = Filter().for_scan()
            decisions = self._decisions
            if decisions is None or not decisions.matches(evaluator):
                decisions = self._decisions = FastDecisions(evaluator)
            item_descr, result = decisions.lookup(tuple(lines))
            LOGGER.debug("Parsed item based on TTS: %s", item_descr)
            if item_descr is None:
                return
            feedback = None if result is None else fast_feedback(item_descr, result, decisions.style)
            if feedback is None:
                self.submit(("clear",))
                return
            # Controller navigation can leave the mouse parked over an unrelated slot.
            slot = (
                hovered_slot() if lines and "mouse button" in lines[-1].lower() and not item_descr.is_in_shop else None
            )
            self.submit(("text", feedback, slot))
        except Exception:
            save_diagnostic("tts_error", img=capture())
            LOGGER.exception(f"Error in vision mode. {src.perception.latest_item_lines()=}")

    @override
    def on_stop(self) -> None:
        get_settings().unregister_change_listener(self._invalidate)
        self._decisions = None
        self.submit(("clear",))


def create_fast_vision_mode() -> FastVisionMode:
    return create_on_ui_thread(FastVisionMode)


def create_match_text(
    matches: Iterable[MatchedFilter], color: str, missing_color: str, missing_limit: int
) -> list[ColoredLine]:
    result: list[ColoredLine] = []
    for match in matches:
        result.append((match.profile, color))
        result.extend((f"  - {affix.name}", color) for affix in match.matched_affixes)
        if match.aspect_match and match.profile != MYTHICS_ALWAYS_KEPT_LABEL:
            result.append(("  - Aspect", color))
        if match.set_match:
            result.append(("  - Set", color))
        result.extend((f"  - {name}", missing_color) for name in match.missing_affixes[:missing_limit])
    return result


def fast_feedback(item_descr: Item, filter_result: FilterResult, style: FeedbackStyle) -> list[ColoredLine] | None:
    if filter_result.skipped or not filter_result.keep:
        return None

    colors = style.colors
    if not filter_result.matched:
        if item_descr.rarity == ItemRarity.Unique:
            return [("Unique", colors.matched)]
        if item_descr.rarity == ItemRarity.Mythic:
            return [("Mythic (Always Kept)", colors.matched)]
        return []

    color = (
        colors.codex_upgrade
        if any(match.profile.endswith(ASPECT_UPGRADES_LABEL) for match in filter_result.matched)
        else colors.matched
    )
    return create_match_text(reversed(filter_result.matched), color, colors.missing, style.missing_limit)
