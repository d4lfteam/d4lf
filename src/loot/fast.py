import logging
import tkinter as tk
from tkinter.font import Font
from typing import TYPE_CHECKING, Literal, override

import src.perception
from src.game_data import ItemRarity
from src.item import ASPECT_UPGRADES_LABEL, MYTHICS_ALWAYS_KEPT_LABEL, FilterResult, Item, MatchedFilter
from src.item.filter import Filter
from src.loot.colors import get_filter_colors, is_ignored_item, visible_missing_affixes
from src.loot.vision_mode import VisionMode, create_on_ui_thread
from src.perception import capture, save_diagnostic
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Iterable

LOGGER = logging.getLogger(__name__)

type ColoredLine = tuple[str, str]
type FastVisionTask = tuple[Literal["clear"]] | tuple[Literal["text"], list[ColoredLine]]


class FastVisionMode(VisionMode[FastVisionTask]):
    def __init__(self, root: tk.Toplevel, canvas: tk.Canvas) -> None:
        super().__init__(root, canvas)
        self._coordinates = get_ui_coordinates()
        self._last_draw: tuple[list[ColoredLine], tuple[int, ...]] | None = None
        self.textbox: tk.Text | None = None
        self.text_font: Font | None = None
        self.clear_timer_id: str | None = None
        canvas.config(height=root.winfo_screenheight(), width=root.winfo_screenwidth())

    @override
    def start(self) -> None:
        get_settings().register_change_listener(self._invalidate)
        super().start()

    def _invalidate(self, _keys: frozenset[str]) -> None:
        self._last_draw = None

    def clear_textbox(self) -> None:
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
        if command[0] == "text":
            key = (command[1], self._coordinates.resolution)
            if self._last_draw == key:
                self.refresh_clear_timer()
                return
            self.insert_colored_lines(command[1])
            self._last_draw = key
        if command[0] == "clear":
            self.clear_textbox()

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
        textbox.place(
            x=x,
            y=y,
            width=max(map(font.measure, rows), default=0) + 4,
            height=(len(rows) + 1) * font.metrics("linespace"),
        )
        self.refresh_clear_timer()

    def refresh_clear_timer(self) -> None:
        if self.clear_timer_id is not None:
            self.root.after_cancel(self.clear_timer_id)

        self.clear_timer_id = self.root.after(5000, self.clear_textbox)

    def request_clear(self) -> None:
        self.submit(("clear",))

    def request_draw(self, lines: list[ColoredLine]) -> None:
        self.submit(("text", lines))

    @override
    def on_tts(self, _: list[str]) -> None:
        try:
            item_descr = src.perception.read_latest_item()
            LOGGER.debug(f"Parsed item based on TTS: {item_descr}")
            if item_descr is None:
                return
            feedback = (
                None if is_ignored_item(item_descr) else fast_feedback(item_descr, Filter().should_keep(item_descr))
            )
            if feedback is None:
                self.request_clear()
            else:
                self.request_draw(feedback)
        except Exception:
            save_diagnostic("tts_error", img=capture())
            LOGGER.exception(f"Error in vision mode. {src.perception.latest_item_lines()=}")

    @override
    def on_stop(self) -> None:
        get_settings().unregister_change_listener(self._invalidate)
        self.request_clear()


def create_fast_vision_mode() -> FastVisionMode:
    return create_on_ui_thread(FastVisionMode)


def create_match_text(matches: Iterable[MatchedFilter], color: str, missing_color: str) -> list[ColoredLine]:
    result: list[ColoredLine] = []
    for match in matches:
        result.append((match.profile, color))
        result.extend((f"  - {affix.name}", color) for affix in match.matched_affixes)
        if match.aspect_match and match.profile != MYTHICS_ALWAYS_KEPT_LABEL:
            result.append(("  - Aspect", color))
        if match.set_match:
            result.append(("  - Set", color))
        result.extend((f"  - {name}", missing_color) for name in visible_missing_affixes(match.missing_affixes))
    return result


def fast_feedback(item_descr: Item, filter_result: FilterResult) -> list[ColoredLine] | None:
    colors = get_filter_colors()
    if filter_result.skipped or not filter_result.keep:
        return None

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
    return create_match_text(reversed(filter_result.matched), color, colors.missing)
