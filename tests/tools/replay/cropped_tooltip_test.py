import logging

import pytest

from src.item import Affix, Aspect, Item
from src.perception import (
    BulletSearchTrace,
    DiagnosticLocatorResult,
    LocatedMarker,
    LocatorDiagnostics,
    LocatorResult,
    TemplateMatch,
)
from src.tools.replay import cropped_tooltip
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


def test_run_replay_annotates_and_logs_every_match_stage(config, replay_image, monkeypatch, caplog) -> None:
    replay_image.write(1000, 1000)
    located = DiagnosticLocatorResult(
        LocatorResult([LocatedMarker("affix", 1, (500, 500), 0.9)], reliable=True),
        LocatorDiagnostics(
            separator=TemplateMatch((40, 60), "item_separator", [30, 50, 20, 10], 0.95),
            long_separator=TemplateMatch((50, 75), "item_long_separator", [40, 70, 20, 10], 0.95),
            affix_bullets=BulletSearchTrace(
                raw=[TemplateMatch((100, 100), "raw", [96, 96, 8, 8], 0.81)],
                rejected_outliers=[TemplateMatch((200, 100), "outlier", [196, 96, 8, 8], 0.82)],
                rejected_duplicates=[TemplateMatch((400, 100), "duplicate", [396, 96, 8, 8], 0.84)],
                accepted=[TemplateMatch((300, 100), "accepted", [296, 96, 8, 8], 0.91)],
            ),
            all_markers=[LocatedMarker("affix", 0, (300, 100), 0.91)],
            selected_markers=[LocatedMarker("affix", 1, (500, 500), 0.9)],
        ),
    )
    monkeypatch.setattr(cropped_tooltip, "locate_affix_markers_with_diagnostics", lambda **_: located)

    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert run_replay(config, display=False)

    output = replay_image.output("template_matches")
    for (row, column), color in {
        (50, 30): (255, 255, 0),
        (70, 40): (255, 255, 0),
        (96, 100): (128, 128, 128),
        (96, 200): (0, 165, 255),
        (96, 400): (0, 165, 255),
        (96, 300): (255, 255, 0),
        (500, 500): (93, 252, 35),
        (500, 493): (93, 252, 35),
        (500, 492): (0, 0, 0),
    }.items():
        assert tuple(output[row, column]) == color
    for expected in (
        "Replay inputs",
        "separator: template=item_separator",
        "long_separator: template=item_long_separator",
        "affix_bullets.raw: count=1",
        "affix_bullets.rejected_outliers: template=outlier",
        "affix_bullets.rejected_duplicates: template=duplicate",
        "affix_bullets.accepted: template=accepted",
        "aspect_bullets: unavailable",
        "all_markers: kind=affix index=0",
        "Selected marker: kind=affix index=1",
        "Final marker: kind=affix index=1",
        "reliable=True",
        "source_template_matches.png",
    ):
        assert expected in caplog.text


def test_run_replay_annotates_a_blank_tooltip_as_a_failure(config, replay_image, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert not run_replay(config, display=False)

    assert tuple(replay_image.output("template_matches")[0, 0]) == (0, 0, 255)
    assert "failure_reason=missing_separator" in caplog.text
