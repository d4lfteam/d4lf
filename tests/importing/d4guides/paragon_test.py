from typing import cast

import pytest

from src.importing.d4guides import paragon as paragon_module


@pytest.mark.parametrize(("rotation", "expected_index"), [(0, 5), (90, 125), (180, 435), (270, 315)])
def test_extract_paragon_steps_transforms_nodes_for_each_rotation(rotation: int, expected_index: int) -> None:
    steps = paragon_module.extract_paragon_steps(
        {
            "boards": [
                {
                    "boardId": "board-id",
                    "boardName": "Cult Leader",
                    "rotation": rotation,
                    "glyphId": "glyph-id",
                    "glyphName": "Exploit",
                    "allocatedNodes": ["0,5", "invalid", "99,99"],
                }
            ]
        },
        "Necromancer",
    )

    board = steps[0][0]
    nodes = cast("list[bool]", board["Nodes"])
    assert board["Name"] == "necromancer-cult-leader"
    assert board["Glyph"] == "necromancer-exploit"
    assert board["Rotation"] == f"{rotation}°"
    assert nodes.count(True) == 1
    assert nodes[expected_index] is True


def test_extract_paragon_steps_normalizes_starter_and_empty_glyph() -> None:
    board = paragon_module.extract_paragon_steps(
        {
            "boards": [
                {
                    "boardId": "starter-id",
                    "boardName": "Starter",
                    "rotation": "0",
                    "glyphId": "",
                    "glyphName": "",
                    "allocatedNodes": [],
                }
            ]
        },
        "Necromancer",
    )[0][0]

    assert board["Name"] == "necromancer-starting-board"
    assert board["Glyph"] == ""
    assert board["GlyphId"] is None


@pytest.mark.parametrize("value", [{}, {"boards": {}}, "invalid", None])
def test_extract_paragon_steps_returns_empty_for_missing_boards(value) -> None:
    assert paragon_module.extract_paragon_steps(value, "Necromancer") == []
