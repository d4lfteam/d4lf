from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import cv2

from src.game_data import ItemType
from src.item import Affix, Item
from src.perception import locate_affix_markers_with_diagnostics
from src.settings import get_ui_coordinates
from src.tools.replay.common import (
    LOGGER,
    draw_failure,
    draw_legend,
    draw_match,
    draw_text,
    game_resolution,
    load_replay_image,
    log_match,
    raise_configuration_error,
    run_replay_main,
    save_replay_output,
)

if TYPE_CHECKING:
    import numpy as np

    from src.perception import DiagnosticLocatorResult, LocatedMarker

RAW_MATCH_COLOR = (128, 128, 128)
REJECTED_MATCH_COLOR = (0, 165, 255)
ACCEPTED_MATCH_COLOR = (255, 255, 0)
FINAL_MARKER_COLOR = (93, 252, 35)
_MARKER_THICKNESS_RATIO = 0.0047


@dataclass
class ReplayConfig:
    aspect_matched: bool
    game_resolution: str
    image_path: Path
    item: Item
    matched_row_indices: list[int]


# Replace these values with the cropped tooltip and the Item captured from production.
REPLAY_CONFIG = ReplayConfig(
    image_path=Path(r"E:\Downloads\test5.png"),
    game_resolution="3840x2160",
    item=Item(
        inherent=[Affix(name="charm_slot")],
        affixes=[
            Affix(name="barrier_generation"),
            Affix(name="sescherons_fury_fury_generation"),
            Affix(name="berserkers_crucible_lucky_hit_up_to_a_chance_to_become_berserking"),
        ],
        item_type=ItemType.HoradricSeal,
    ),
    matched_row_indices=[2],
    aspect_matched=False,
)


def _log_markers(stage: str, markers: list[LocatedMarker]) -> None:
    for marker in markers:
        LOGGER.info(
            "%s: kind=%s index=%d center=%s confidence=%.4f",
            stage,
            marker.kind,
            marker.index,
            marker.center,
            marker.confidence,
        )


def _annotate(image: np.ndarray, located: DiagnosticLocatorResult, marker_size: int) -> np.ndarray:
    annotated = image.copy()
    diagnostics = located.diagnostics
    for stage, match in (("separator", diagnostics.separator), ("long_separator", diagnostics.long_separator)):
        log_match(stage, match)
        draw_match(annotated, stage, match, ACCEPTED_MATCH_COLOR, 2)
    for kind, trace in (("affix", diagnostics.affix_bullets), ("aspect", diagnostics.aspect_bullets)):
        if trace is None:
            LOGGER.info("%s_bullets: unavailable", kind)
            continue
        for stage, matches, color in (
            ("raw", trace.raw, RAW_MATCH_COLOR),
            ("rejected_outliers", trace.rejected_outliers, REJECTED_MATCH_COLOR),
            ("rejected_duplicates", trace.rejected_duplicates, REJECTED_MATCH_COLOR),
            ("accepted", trace.accepted, ACCEPTED_MATCH_COLOR),
        ):
            LOGGER.info("%s_bullets.%s: count=%d", kind, stage, len(matches))
            for match in matches:
                log_match(f"{kind}_bullets.{stage}", match)
                draw_match(annotated, f"{kind} {stage}", match, color, 2)
    _log_markers("all_markers", diagnostics.all_markers or [])
    _log_markers("Selected marker", diagnostics.selected_markers)
    _log_markers("Final marker", located.result.markers)
    draw_legend(
        annotated,
        "Template matching replay",
        [
            (RAW_MATCH_COLOR, "Raw matches"),
            (REJECTED_MATCH_COLOR, "Rejected matches"),
            (ACCEPTED_MATCH_COLOR, "Accepted template regions"),
            (FINAL_MARKER_COLOR, "Final production markers"),
        ],
        min_width=280,
        width_ratio=0.7,
    )

    half_size = max(1, marker_size // 2)
    for marker in located.result.markers:
        x, y = marker.center
        cv2.rectangle(annotated, (x - half_size, y - half_size), (x + half_size, y + half_size), FINAL_MARKER_COLOR, -1)
        label_position = (max(0, x + half_size + 4), max(15, y))
        draw_text(annotated, f"{marker.kind}[{marker.index}]", label_position, FINAL_MARKER_COLOR, 1)
    if not located.result.reliable:
        draw_failure(annotated, diagnostics.failure_reason)
    return annotated


def run_replay(config: ReplayConfig, *, display: bool = True) -> bool:
    image = load_replay_image(config.image_path, label="Tooltip image")
    if config.aspect_matched and config.item.aspect is None:
        raise_configuration_error("Aspect-matched was requested, but the item has no aspect.")
    rows = config.item.inherent + config.item.affixes
    indices = config.matched_row_indices
    if len(indices) != len(set(indices)):
        raise_configuration_error("Matched row indices contain a duplicate.")
    if any(index not in range(len(rows)) for index in indices):
        raise_configuration_error(f"Matched row index is out of range; item has {len(rows)} inherent and affix rows.")
    LOGGER.info("Replay inputs: %s", config)

    with game_resolution(config.game_resolution):
        located = locate_affix_markers_with_diagnostics(
            tooltip_image=image,
            item=config.item,
            matched_affixes=[rows[index] for index in indices],
            aspect_matched=config.aspect_matched,
        )
        marker_size = int(get_ui_coordinates().resolution[1] * _MARKER_THICKNESS_RATIO) * 3
    annotated = _annotate(image, located, marker_size)
    LOGGER.info(
        "Replay reliability: reliable=%s failure_reason=%s", located.result.reliable, located.diagnostics.failure_reason
    )
    save_replay_output(
        config.image_path.with_name(f"{config.image_path.stem}_template_matches.png"),
        annotated,
        window_name="D4LF cropped tooltip replay",
        display=display,
    )
    return located.result.reliable


if __name__ == "__main__":
    raise SystemExit(run_replay_main(partial(run_replay, REPLAY_CONFIG)))
