from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import cv2

from src.game_data import ItemType
from src.item import Affix, Item
from src.perception import LocatorDiagnostics, locate_affix_markers
from src.settings import get_ui_coordinates
from src.tools.replay.common import (
    LOGGER,
    draw_failure,
    draw_legend,
    draw_text,
    game_resolution,
    load_replay_image,
    raise_configuration_error,
    run_replay_main,
    save_replay_output,
)

if TYPE_CHECKING:
    import numpy as np

    from src.perception import LocatorResult

ROW_COLOR = (255, 255, 0)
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


def _annotate(
    image: np.ndarray, result: LocatorResult, diagnostics: LocatorDiagnostics, marker_size: int
) -> np.ndarray:
    annotated = image.copy()
    LOGGER.info(
        "Row search: header=%s bottom=%s centers=%s", diagnostics.header, diagnostics.bottom, diagnostics.centers
    )
    for y in (diagnostics.header, diagnostics.bottom):
        if y is not None:
            cv2.line(annotated, (0, y), (image.shape[1], y), ROW_COLOR, 2)
    for point in diagnostics.centers:
        cv2.circle(annotated, point, marker_size // 2, ROW_COLOR, 2)
    draw_legend(
        annotated,
        "Tooltip row replay",
        [(ROW_COLOR, "Search bounds and rows"), (FINAL_MARKER_COLOR, "Selected rows")],
        min_width=280,
        width_ratio=0.7,
    )
    half_size = max(1, marker_size // 2)
    for marker in result.markers:
        LOGGER.info("Selected %s[%d] at %s", marker.kind, marker.index, marker.center)
        x, y = marker.center
        cv2.rectangle(annotated, (x - half_size, y - half_size), (x + half_size, y + half_size), FINAL_MARKER_COLOR, -1)
        draw_text(annotated, f"{marker.kind}[{marker.index}]", (x + half_size + 4, y), FINAL_MARKER_COLOR, 1)
    if not result.reliable:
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
        diagnostics = LocatorDiagnostics()
        result = locate_affix_markers(
            diagnostics=diagnostics,
            tooltip_image=image,
            item=config.item,
            matched_affixes=[rows[index] for index in indices],
            aspect_matched=config.aspect_matched,
        )
        marker_size = int(get_ui_coordinates().resolution[1] * _MARKER_THICKNESS_RATIO) * 3
    annotated = _annotate(image, result, diagnostics, marker_size)
    LOGGER.info("Replay reliability: reliable=%s failure_reason=%s", result.reliable, diagnostics.failure_reason)
    save_replay_output(
        config.image_path.with_name(f"{config.image_path.stem}_rows.png"),
        annotated,
        window_name="D4LF cropped tooltip replay",
        display=display,
    )
    return result.reliable


if __name__ == "__main__":
    raise SystemExit(run_replay_main(partial(run_replay, REPLAY_CONFIG)))
