import logging
import re
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from statistics import median
from time import perf_counter_ns
from typing import TYPE_CHECKING, NoReturn

import cv2

from src.logger import setup
from src.settings import get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Sequence
    from pathlib import Path

    import numpy as np

    from src.perception import TemplateMatch

type Color = tuple[int, int, int]

LOGGER = logging.getLogger("d4lf")

FAILURE_COLOR = (0, 0, 255)
PANEL_BACKGROUND_COLOR = (30, 30, 30)
TEXT_COLOR = (255, 255, 255)


@dataclass
class Timings:
    samples: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))

    def rounds(self, count: int) -> Generator[Timings]:
        # The first round warms caches, so its samples go to a discarded instance.
        yield Timings()
        for _ in range(count):
            yield self

    def measure[**P, T](self, name: str, fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        start = perf_counter_ns()
        result = fn(*args, **kwargs)
        self.samples[name].append((perf_counter_ns() - start) / 1e6)
        return result

    def report(self) -> dict[str, float]:
        return {name: round(median(values), 4) for name, values in self.samples.items()}


def reject(message: str) -> NoReturn:
    raise ValueError(message)


class ReplayConfigurationError(ValueError):
    pass


def raise_configuration_error(message: str) -> NoReturn:
    raise ReplayConfigurationError(message)


def load_replay_image(path: Path, *, label: str) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise_configuration_error(f"{label} cannot be read: {path}")
    return image


def write_image(path: Path, image: np.ndarray) -> None:
    if not cv2.imwrite(str(path), image):
        message = f"Could not write replay output: {path}"
        raise OSError(message)


def save_replay_output(path: Path, image: np.ndarray, *, window_name: str, display: bool) -> None:
    LOGGER.info("Replay output: %s", path)
    write_image(path, image)
    if display:
        cv2.imshow(window_name, image)
        cv2.waitKey(0)
        cv2.destroyWindow(window_name)


def run_replay_main(replay: Callable[[], bool]) -> int:
    setup(enable_stdout=True)
    try:
        succeeded = replay()
    except ReplayConfigurationError as error:
        LOGGER.error("Replay configuration error: %s", error)
        return 2
    return 0 if succeeded else 1


@contextmanager
def game_resolution(resolution: str) -> Generator[None]:
    if re.fullmatch(r"[1-9]\d*x[1-9]\d*", resolution) is None:
        raise_configuration_error(f"Game resolution must use WIDTHxHEIGHT form, got {resolution!r}.")
    ui = get_ui_coordinates()
    previous = "x".join(map(str, ui.resolution))
    ui.set_resolution(resolution)
    try:
        yield
    finally:
        ui.set_resolution(previous)


def log_match(stage: str, match: TemplateMatch | None) -> None:
    if match is None:
        LOGGER.info("%s: unavailable", stage)
        return
    LOGGER.info(
        "%s: template=%s center=%s region=%s confidence=%.4f",
        stage,
        match.name,
        match.center,
        match.region,
        match.score,
    )


def font_scale(image: np.ndarray) -> float:
    return max(0.45, min(1.0, image.shape[0] / 800))


def draw_text(image: np.ndarray, text: str, position: tuple[int, int], color: Color, thickness: int) -> None:
    cv2.putText(image, text, position, cv2.FONT_HERSHEY_SIMPLEX, font_scale(image), color, thickness, cv2.LINE_AA)


def draw_region(image: np.ndarray, region: Sequence[int], label: str, color: Color, thickness: int = 3) -> None:
    x, y, width, height = region
    cv2.rectangle(image, (x, y), (x + width, y + height), color, thickness)
    draw_text(image, label, (max(0, x), max(18, y - 2 * thickness)), color, min(2, thickness - 1))


def draw_match(image: np.ndarray, stage: str, match: TemplateMatch | None, color: Color, thickness: int = 3) -> None:
    if match is not None:
        draw_region(image, match.region, f"{stage}: {match.name} ({match.score:.2f})", color, thickness)


def draw_failure(image: np.ndarray, reason: str | None) -> None:
    cv2.rectangle(image, (0, 0), (image.shape[1] - 1, 40), FAILURE_COLOR, -1)
    draw_text(image, f"FAILURE: {reason}".replace("_", " "), (8, 29), TEXT_COLOR, 2)


def draw_legend(
    image: np.ndarray, title: str, entries: Sequence[tuple[Color | None, str]], *, min_width: int, width_ratio: float
) -> None:
    scale = font_scale(image)
    line_height = max(20, int(25 * scale))
    panel_height = line_height * (len(entries) + 1) + 10
    panel_width = min(image.shape[1], max(min_width, int(image.shape[1] * width_ratio)))
    panel_top = max(0, int(image.shape[0]) - panel_height)
    overlay = image.copy()
    cv2.rectangle(overlay, (0, panel_top), (panel_width, image.shape[0]), PANEL_BACKGROUND_COLOR, -1)
    cv2.addWeighted(overlay, 0.78, image, 0.22, 0, image)
    cv2.putText(image, title, (8, panel_top + line_height), cv2.FONT_HERSHEY_SIMPLEX, scale, TEXT_COLOR, 1)
    for row, (color, label) in enumerate(entries, start=1):
        y = panel_top + line_height * (row + 1) - 5
        label_x = 8
        if color is not None:
            cv2.rectangle(image, (8, y - line_height + 5), (24, y + 2), color, -1)
            label_x = 32
        cv2.putText(image, label, (label_x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, TEXT_COLOR, 1)
