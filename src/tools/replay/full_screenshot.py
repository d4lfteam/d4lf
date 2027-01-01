from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import cv2

from src.perception import DescrDetection, find_descr_with_diagnostics
from src.tools.replay.common import (
    LOGGER,
    draw_failure,
    draw_legend,
    draw_match,
    draw_region,
    game_resolution,
    load_replay_image,
    log_match,
    run_replay_main,
    save_replay_output,
    write_image,
)

if TYPE_CHECKING:
    import numpy as np

RAW_MATCH_COLOR = (128, 128, 128)
SEPARATOR_MATCH_COLOR = (255, 255, 0)
BOTTOM_MATCH_COLOR = (255, 0, 255)
CROP_COLOR = (0, 255, 0)
ANCHOR_COLOR = (0, 255, 255)


@dataclass
class ReplayConfig:
    game_resolution: str
    image_path: Path
    item_anchor: tuple[int, int]


# Replace these values with a full game screenshot and the hovered item's center.
# Use the generated *_cropped.png as input to cropped_tooltip.py for marker matching.
REPLAY_CONFIG = ReplayConfig(
    image_path=Path("/Users/chris/Downloads/schoof1.png"), game_resolution="1920x1080", item_anchor=(623, 703)
)


def _annotate(image: np.ndarray, detection: DescrDetection, anchor: tuple[int, int]) -> np.ndarray:
    annotated = image.copy()
    for stage, match, color in (
        ("top_left", detection.top_left_match, RAW_MATCH_COLOR),
        ("separator", detection.separator_match, SEPARATOR_MATCH_COLOR),
        ("bottom", detection.bottom_match, BOTTOM_MATCH_COLOR),
    ):
        log_match(stage, match)
        draw_match(annotated, stage, match, color)
    if detection.crop_roi is not None:
        draw_region(annotated, detection.crop_roi, "cropped tooltip region", CROP_COLOR, 4)
    cv2.drawMarker(annotated, anchor, ANCHOR_COLOR, cv2.MARKER_CROSS, 36, 3)
    if not detection.found:
        draw_failure(annotated, detection.failure_reason)
    draw_legend(
        annotated,
        "Full screenshot replay",
        [
            (RAW_MATCH_COLOR, "Detected tooltip frame"),
            (SEPARATOR_MATCH_COLOR, "Detected short separator"),
            (BOTTOM_MATCH_COLOR, "Detected bottom edge"),
            (CROP_COLOR, "Cropped tooltip saved"),
            (ANCHOR_COLOR, "Configured item anchor"),
        ],
        min_width=390,
        width_ratio=0.55,
    )
    return annotated


def run_replay(config: ReplayConfig, *, display: bool = True) -> bool:
    image = load_replay_image(config.image_path, label="Full screenshot image")
    LOGGER.info("Full replay inputs: %s", config)
    with game_resolution(config.game_resolution):
        detection = find_descr_with_diagnostics(image, config.item_anchor)
    annotated = _annotate(image, detection, config.item_anchor)
    LOGGER.info(
        "Full replay detection: found=%s failure_reason=%s crop_roi=%s",
        detection.found,
        detection.failure_reason,
        detection.crop_roi,
    )
    stem = config.image_path.stem
    if detection.cropped_descr is not None:
        write_image(config.image_path.with_name(f"{stem}_cropped.png"), detection.cropped_descr)
    save_replay_output(
        config.image_path.with_name(f"{stem}_full_template_matches.png"),
        annotated,
        window_name="D4LF full screenshot replay",
        display=display,
    )
    return detection.found


if __name__ == "__main__":
    raise SystemExit(run_replay_main(partial(run_replay, REPLAY_CONFIG)))
