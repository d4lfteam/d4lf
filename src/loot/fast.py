import logging
import tkinter as tk
from tkinter import font
from tkinter.font import Font
from typing import TYPE_CHECKING, Literal, override

import src.perception
from src.game_data import ItemRarity
from src.item import ASPECT_UPGRADES_LABEL, MYTHICS_ALWAYS_KEPT_LABEL, FilterResult, Item, MatchedFilter
from src.item.filter import Filter
from src.loot.colors import get_filter_colors, is_ignored_item, visible_missing_affixes
from src.loot.vision_mode import VisionMode, create_on_ui_thread
from src.perception import capture, screenshot
from src.settings import get_settings, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Iterable

LOGGER = logging.getLogger(__name__)

type ColoredLine = tuple[str, str]
type FastVisionTask = tuple[Literal["clear"]] | tuple[Literal["text"], list[ColoredLine]]


class FastVisionMode(VisionMode[FastVisionTask]):
    def __init__(self, root: tk.Toplevel, canvas: tk.Canvas) -> None:
        super().__init__(root, canvas)
        self.textbox: tk.Text | None = None
        self.clear_timer_id: str | None = None
        canvas.config(height=root.winfo_screenheight(), width=root.winfo_screenwidth())

    def clear_textbox(self) -> None:
        if self.textbox is not None:
            self.textbox.destroy()
            self.textbox = None

    def create_textbox(self) -> tk.Text:
        self.clear_textbox()
        minimum_font = Font(family="Courier New", size=get_settings().general.minimum_overlay_font_size)
        textbox = tk.Text(self.root, bg="black", wrap=tk.WORD, borderwidth=0, highlightthickness=0, font=minimum_font)
        coordinates = get_settings().advanced_options.fast_vision_mode_coordinates
        if coordinates is None:
            x = get_ui_coordinates().resolution[0] / 2
            y = get_ui_coordinates().resolution[1] * 2 / 3
        else:
            x, y = coordinates
        textbox.place(x=x, y=y)
        self.textbox = textbox
        return textbox

    @override
    def draw(self, command: FastVisionTask) -> None:
        if command[0] == "text":
            self.insert_colored_lines(command[1])
        if command[0] == "clear":
            self.clear_textbox()

    def insert_colored_lines(self, lines: list[ColoredLine]) -> None:
        textbox = self.create_textbox()
        for text, color in lines:
            textbox.tag_configure(color, foreground=color)
            textbox.insert(tk.END, text + "\n", color)
        textbox.config(state=tk.DISABLED)
        adjust_textbox_size(textbox)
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
            screenshot("tts_error", img=capture())
            LOGGER.exception(f"Error in vision mode. {src.perception.latest_item_lines()=}")

    @override
    def on_stop(self) -> None:
        self.request_clear()


def adjust_textbox_size(textbox: tk.Text) -> None:
    textbox.update_idletasks()
    text_content = textbox.get(1.0, tk.END)
    text_font = font.Font(font=textbox.cget("font"))
    width = max(text_font.measure(line) for line in text_content.splitlines()) + 4
    height = max(1, text_content.count("\n")) * text_font.metrics("linespace")
    textbox.place_configure(width=width, height=height)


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
