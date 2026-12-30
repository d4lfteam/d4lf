import logging

import numpy as np

from src.perception import DescrDetection, TemplateMatch
from src.tools.replay import full_screenshot
from src.tools.replay.full_screenshot import ReplayConfig, run_replay


def test_run_replay_saves_crop_and_composes_full_annotation(replay_image, monkeypatch, caplog) -> None:
    detection = DescrDetection(
        found=True,
        cropped_descr=np.full((200, 240, 3), 7, dtype=np.uint8),
        crop_roi=[120, 80, 240, 200],
        top_left_match=TemplateMatch((180, 100), "item_top_left_legendary", [170, 90, 20, 20], 0.93),
        separator_match=TemplateMatch((200, 150), "item_seperator_short_legendary", [190, 145, 20, 10], 0.91),
        bottom_match=TemplateMatch((200, 350), "item_bottom_edge", [190, 345, 20, 10], 0.89),
    )
    monkeypatch.setattr(full_screenshot, "find_descr_with_diagnostics", lambda *_args: detection)
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert run_replay(ReplayConfig("3840x2160", replay_image.path, (300, 100)), display=False)

    np.testing.assert_array_equal(replay_image.output("cropped"), detection.cropped_descr)
    output = replay_image.output("full_template_matches")
    assert tuple(output[90, 170]) == (128, 128, 128)
    assert tuple(output[80, 120]) == (0, 255, 0)
    for expected in (
        "top_left: template=item_top_left_legendary",
        "separator: template=item_seperator_short_legendary",
        "bottom: template=item_bottom_edge",
        "Full replay detection: found=True failure_reason=None crop_roi=[120, 80, 240, 200]",
    ):
        assert expected in caplog.text


def test_run_replay_annotates_a_blank_screenshot_as_a_failure(replay_image, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="d4lf"):
        assert not run_replay(ReplayConfig("1920x1080", replay_image.path, (300, 100)), display=False)

    assert tuple(replay_image.output("full_template_matches")[0, 0]) == (0, 0, 255)
    assert not replay_image.path.with_name("source_cropped.png").exists()
    assert "failure_reason=missing_top_left_border" in caplog.text
