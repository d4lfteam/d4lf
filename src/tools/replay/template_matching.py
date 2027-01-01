from dataclasses import dataclass
from functools import partial
from pathlib import Path

from src.perception import SearchConfig, search
from src.settings import BASE_DIR
from src.tools.replay.common import (
    LOGGER,
    draw_legend,
    draw_region,
    game_resolution,
    load_replay_image,
    log_match,
    raise_configuration_error,
    run_replay_main,
    save_replay_output,
)

MATCH_COLOR = (0, 255, 255)

TEMPLATES = [path.stem for path in (BASE_DIR / "assets/templates/item_descr").glob("affix_bullet_point*.png")]


@dataclass
class ReplayConfig:
    game_resolution: str
    image_path: Path
    templates: list[str]
    threshold: float


REPLAY_CONFIG = ReplayConfig(
    image_path=Path("/Users/chris/Downloads/asd.png"), templates=TEMPLATES, threshold=0.8, game_resolution="3840x2160"
)


def run_replay(config: ReplayConfig, *, display: bool = True) -> bool:
    image = load_replay_image(config.image_path, label="Screen image")
    if not config.templates:
        raise_configuration_error("Templates must be a non-empty list of template names.")
    if not 0 <= config.threshold <= 1:
        raise_configuration_error("Minimum threshold must be a number between 0 and 1.")
    LOGGER.info("Template matching inputs: %s", config)
    with game_resolution(config.game_resolution):
        matches = search(
            config.templates,
            image,
            SearchConfig(threshold=config.threshold, use_grayscale=True, mode="all", use_parallel=False),
        ).matches
    LOGGER.info("Template matching: count=%d", len(matches))
    for match in matches:
        log_match("Template match", match)
        draw_region(image, match.region, f"{match.name} ({match.score:.2f})", MATCH_COLOR)
    draw_legend(
        image,
        "Template matching replay",
        [
            (None, f"Templates: {len(config.templates)}"),
            (None, f"Minimum confidence: {config.threshold:.2f}"),
            (None, f"Matches: {len(matches)}"),
        ],
        min_width=430,
        width_ratio=0.65,
    )
    save_replay_output(
        config.image_path.with_name(f"{config.image_path.stem}_all_template_matches.png"),
        image,
        window_name="D4LF template matching replay",
        display=display,
    )
    return bool(matches)


if __name__ == "__main__":
    raise SystemExit(run_replay_main(partial(run_replay, REPLAY_CONFIG)))
