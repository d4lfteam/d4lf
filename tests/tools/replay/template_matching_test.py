import logging

import pytest

from src.perception import SearchConfig, SearchResult, TemplateMatch
from src.tools.replay import template_matching
from src.tools.replay.common import ReplayConfigurationError
from src.tools.replay.template_matching import TEMPLATES, ReplayConfig, run_replay


@pytest.mark.parametrize(
    ("templates", "threshold", "message"),
    [([], 0.8, "non-empty list"), (TEMPLATES, -0.1, "between 0 and 1"), (TEMPLATES, 1.1, "between 0 and 1")],
)
def test_run_replay_rejects_invalid_inputs(replay_image, templates, threshold, message) -> None:
    config = ReplayConfig("300x200", replay_image.path, templates, threshold)
    with pytest.raises(ReplayConfigurationError, match=message):
        run_replay(config, display=False)


def test_run_replay_matches_all_templates_logs_confidence_and_saves_annotation(replay_image, mocker, caplog) -> None:
    templates = ["rerolled_bullet_point_1", "rerolled_bullet_point_2"]
    matches = [
        TemplateMatch(center=(40, 50), region=[30, 40, 20, 20], name=templates[0], score=0.93),
        TemplateMatch(center=(100, 120), region=[90, 110, 20, 20], name=templates[1], score=0.87),
    ]
    search = mocker.patch.object(template_matching, "search", return_value=SearchResult(matches=matches))
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert run_replay(ReplayConfig("300x200", replay_image.path, templates, 0.8), display=False)

    search.assert_called_once_with(
        templates, mocker.ANY, SearchConfig(threshold=0.8, use_grayscale=True, mode="all", use_parallel=False)
    )
    assert tuple(replay_image.output("all_template_matches")[40, 30]) == (0, 255, 255)
    assert "game_resolution='300x200'" in caplog.text
    assert "Template matching: count=2" in caplog.text
    for name, confidence in zip(templates, ("0.9300", "0.8700"), strict=True):
        assert any(name in message and f"confidence={confidence}" in message for message in caplog.messages)


def test_run_replay_fails_without_matches(replay_image) -> None:
    assert not run_replay(ReplayConfig("1920x1080", replay_image.path, TEMPLATES[:1], 0.8), display=False)
