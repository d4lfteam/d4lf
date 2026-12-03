from typing import cast

import pytest

from src.importing.d4guides.paragon import ParagonBoard, paragon_steps


@pytest.mark.parametrize(("rotation", "expected_index"), [(0, 5), (90, 125), (180, 435), (270, 315)])
def test_paragon_steps_rotate_nodes(rotation: int, expected_index: int) -> None:
    board: ParagonBoard = {
        "boardName": "Cult Leader",
        "rotation": rotation,
        "glyphName": "Exploit",
        "allocatedNodes": ["0,5"],
    }

    result = paragon_steps([board], "Necromancer")[0][0]

    nodes = cast("list[bool]", result["Nodes"])
    assert result["Name"] == "necromancer-cult-leader"
    assert result["Glyph"] == "necromancer-exploit"
    assert result["Rotation"] == f"{rotation}°"
    assert nodes.count(True) == 1
    assert nodes[expected_index]


def test_paragon_steps_rename_starter_and_keep_missing_glyph_empty() -> None:
    board: ParagonBoard = {"boardName": "Starter", "rotation": 0, "glyphName": None, "allocatedNodes": []}

    result = paragon_steps([board], "Necromancer")[0][0]

    assert result["Name"] == "necromancer-starting-board"
    assert result["Glyph"] == ""


def test_paragon_steps_without_boards() -> None:
    assert paragon_steps([], "Necromancer") == []
