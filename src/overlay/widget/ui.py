import tkinter as tk
from contextlib import suppress
from typing import Literal

from src.loot import get_filter_colors
from src.overlay.statistics import SessionStats
from src.overlay.widget.shared import (
    ACCENT,
    CARD_BG,
    HELLTIDE_RED,
    LEGION_BLUE,
    LOGGER,
    TEXT,
    WB_ORANGE,
    BossTimerContract,
)
from src.settings import get_settings


class _OverlayUI(BossTimerContract):
    def _setup_ui(self) -> None:
        self.labels_to_resize = []
        stats = SessionStats()
        colors = get_filter_colors()
        is_colorblind = False
        with suppress(Exception):
            is_colorblind = get_settings().general.colorblind_mode
        title_fg = colors.matched if is_colorblind else LEGION_BLUE
        gold_fg = colors.matched if is_colorblind else ACCENT
        gold, exp = self.settings.capture_gold_stats, self.settings.capture_exp_stats

        self.overlay_frame = tk.Frame(self, bg=CARD_BG, highlightthickness=1, highlightbackground=colors.matched)
        self.overlay_frame.pack(padx=5, pady=5)

        self.wb_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self._add_label(self.wb_group, "World Boss:", colors.codex_upgrade if is_colorblind else WB_ORANGE)
        self.wb_timer = self._add_label(self.wb_group, "--:--:--")

        self.legion_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self.lbl_legion = self._add_label(self.legion_group, "Legion:", title_fg)
        self.legion_timer = self._add_label(self.legion_group, "--:--:--")

        self.ht_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self.lbl_ht = self._add_label(self.ht_group, "Helltide:", colors.no_match if is_colorblind else HELLTIDE_RED)
        self.ht_timer = self._add_label(self.ht_group, "--:--:--")

        self.stats_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self.lbl_gph_title = self._add_label(self.stats_group, "GPH:", gold_fg)
        self.gph_value_label = self._add_label(self.stats_group, "Pending" if gold else "0")
        self.lbl_total_gained_title = self._add_label(self.stats_group, "|Gained:", gold_fg)
        self.total_gained_value_label = self._add_label(self.stats_group, f"{stats.total_gold:,}" if gold else "0")

        self.exp_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self.lbl_eph_title = self._add_label(self.exp_group, "EPH:", title_fg)
        self.eph_value_label = self._add_label(self.exp_group, "Pending" if exp else "0")
        self.lbl_total_exp_title = self._add_label(self.exp_group, "|Exp:", title_fg)
        self.total_exp_value_label = self._add_label(self.exp_group, f"{stats.total_exp:,}" if exp else "0")

        self.t2l_group = tk.Frame(self.overlay_frame, bg=CARD_BG)
        self.lbl_t2l_title = self._add_label(self.t2l_group, "T2L:", title_fg)
        self.t2l_value_label = self._add_label(self.t2l_group, "-")
        self.lbl_next_scan_title = self._add_label(self.t2l_group, "|Next Scan:", title_fg)
        self.next_scan_value_label = self._add_label(self.t2l_group, "Ready")

        self._repack()
        self.geometry(f"+{self.x}+{self.y}")

    def _add_label(self, group: tk.Frame, text: str, fg: str = TEXT) -> tk.Label:
        """Create a bold, left-packed label that follows overlay font resizing."""
        label = tk.Label(group, text=text, bg=CARD_BG, fg=fg, font=self._bold_font)
        label.pack(side="left")
        self.labels_to_resize.append(label)
        return label

    def _repack(self) -> None:
        """Recalculate component packing based on current settings."""
        LOGGER.debug(
            "Repacking overlay. "
            f"show_gold={self.settings.show_gold}, _gold_initialized={self._gold_initialized}, "
            f"show_gph={self.settings.show_gph}, show_total_gold={self.settings.show_total_gold}, "
            f"show_exp={self.settings.show_exp}, _exp_initialized={self._exp_initialized}, "
            f"show_eph={self.settings.show_eph}, show_total_exp={self.settings.show_total_exp}, "
            f"show_t2l={self.settings.show_t2l}, show_next_scan={self.settings.show_next_scan}"
        )
        # Hide everything first
        self.wb_group.pack_forget()
        self.legion_group.pack_forget()
        self.ht_group.pack_forget()
        self.stats_group.pack_forget()
        self.exp_group.pack_forget()
        self.t2l_group.pack_forget()

        side: Literal["top", "left"] = "top" if self.settings.orientation == "vertical" else "left"
        anchor: Literal["w"] | None = "w" if self.settings.orientation == "vertical" else None

        def pack_group(group: tk.Frame) -> None:
            if anchor is None:
                group.pack(side=side, padx=2)
            else:
                group.pack(side=side, anchor=anchor, padx=2)

        if self.settings.show_wb:
            pack_group(self.wb_group)
        if self.settings.show_legion:
            pack_group(self.legion_group)
        if self.settings.show_ht:
            pack_group(self.ht_group)
        if self.settings.capture_gold_stats and (self.settings.show_gph or self.settings.show_total_gold):
            _repack_row(
                (self.lbl_gph_title, self.gph_value_label, self.lbl_total_gained_title, self.total_gained_value_label),
                "Gained:",
                show=(self.settings.show_gph, self.settings.show_total_gold),
                pending=not self._gold_initialized,
            )
            pack_group(self.stats_group)
        if self.settings.capture_exp_stats:
            if self.settings.show_eph or self.settings.show_total_exp:
                _repack_row(
                    (self.lbl_eph_title, self.eph_value_label, self.lbl_total_exp_title, self.total_exp_value_label),
                    "Exp:",
                    show=(self.settings.show_eph, self.settings.show_total_exp),
                    pending=not self._exp_initialized,
                )
                pack_group(self.exp_group)
            if self.settings.show_t2l or self.settings.show_next_scan:
                _repack_row(
                    (self.lbl_t2l_title, self.t2l_value_label, self.lbl_next_scan_title, self.next_scan_value_label),
                    "Next Scan:",
                    show=(self.settings.show_t2l, self.settings.show_next_scan),
                    pending=False,
                )
                pack_group(self.t2l_group)


def _repack_row(
    labels: tuple[tk.Label, tk.Label, tk.Label, tk.Label], second_title: str, *, show: tuple[bool, bool], pending: bool
) -> None:
    """Pack the visible title/value pairs; the second title gets a "|" separator only after the first."""
    first_title, first_value, second_label, second_value = labels
    for label in labels:
        label.pack_forget()
    if show[0]:
        if pending:
            first_value.config(text="Pending")
        first_title.pack(side="left")
        first_value.pack(side="left")
    if show[1]:
        second_label.config(text=f"|{second_title}" if show[0] else second_title)
        second_label.pack(side="left")
        second_value.pack(side="left")
