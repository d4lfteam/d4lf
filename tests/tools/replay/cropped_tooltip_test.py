import logging

import cv2
import numpy as np
import pytest

from src.item import Affix, Aspect, Item
from src.tools.replay.common import ReplayConfigurationError
from src.tools.replay.cropped_tooltip import ReplayConfig, run_replay


@pytest.fixture
def config(replay_image) -> ReplayConfig:
    return ReplayConfig(
        aspect_matched=True,
        game_resolution="1920x1080",
        image_path=replay_image.path,
        item=Item(
            inherent=[Affix(name="inherent")],
            affixes=[Affix(name="life"), Affix(name="armor")],
            aspect=Aspect(name="test_aspect"),
        ),
        matched_row_indices=[1],
    )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("matched_row_indices", [1, 1], "duplicate"),
        ("matched_row_indices", [3], "out of range"),
        ("matched_row_indices", [-1], "out of range"),
        ("item", Item(affixes=[Affix(name="life")]), "aspect"),
    ],
)
def test_run_replay_rejects_invalid_inputs(config, field, value, message) -> None:
    setattr(config, field, value)
    with pytest.raises(ReplayConfigurationError, match=message):
        run_replay(config, display=False)


def test_run_replay_draws_detected_and_selected_rows(config, replay_image, caplog) -> None:
    config.image_path = replay_image.path
    image = np.zeros((900, 720, 3), np.uint8)
    image[200:202, :320] = 90
    for y in (300, 450, 550, 650):
        image[y - 8 : y + 8, 24:40] = 150
    cv2.imwrite(str(config.image_path), image)
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert run_replay(config, display=False)
    output = replay_image.output("rows")
    assert tuple(output[300, 32]) == (150, 150, 150)
    assert tuple(output[450, 32]) == (93, 252, 35)
    assert tuple(output[650, 32]) == (93, 252, 35)
    assert "Selected affix[1]" in caplog.text
    assert "Selected aspect[0]" in caplog.text


def test_run_replay_annotates_a_blank_tooltip_as_a_failure(config, replay_image, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert not run_replay(config, display=False)

    assert tuple(replay_image.output("rows")[0, 0]) == (0, 0, 255)
    assert "failure_reason=missing_separator" in caplog.text
