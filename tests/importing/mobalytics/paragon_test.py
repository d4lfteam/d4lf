from typing import cast

import pytest

from src.importing.mobalytics.paragon import extract_mobalytics_paragon_steps


def test_mobalytics_paragon_extractor_returns_empty_for_missing_data() -> None:
    assert extract_mobalytics_paragon_steps({}) == []


@pytest.mark.parametrize(
    ("board_slug", "node_slug", "rotation", "expected_index"),
    [
        ("barbarian-starting-board", "barbarian-starting-board", 0, 283),
        ("barbarian-starting-board", "barbarian-starting-board", 90, 217),
        ("barbarian-starting-board", "barbarian-starting-board", 180, 157),
        ("barbarian-starting-board", "barbarian-starting-board", 270, 223),
        ("barbarian-starter-board", "barbarian-starter-board", 0, 283),
        ("barbarian-starter-board", "barbarian-starting-board", 0, 283),
    ],
)
def test_mobalytics_paragon_steps_map_rotated_nodes(
    board_slug: str, node_slug: str, rotation: int, expected_index: int
) -> None:
    [[board]] = extract_mobalytics_paragon_steps(
        {
            "boards": [{"board": {"slug": board_slug}, "glyph": {"slug": "barbarian-exploit"}, "rotation": rotation}],
            "nodes": [{"slug": f"{node_slug}-x11-y14"}, {"slug": "barbarian-warbringer-x1-y1"}],
        }
    )

    assert board["Name"] == "barbarian-starting-board"
    assert board["Glyph"] == "barbarian-exploit"
    assert board["Rotation"] == f"{rotation}°"
    assert [index for index, active in enumerate(cast("list[bool]", board["Nodes"])) if active] == [expected_index]
