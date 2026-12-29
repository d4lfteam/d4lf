from typing import TYPE_CHECKING, cast

import pytest

from src.importing.maxroll import extract_maxroll_paragon_steps

if TYPE_CHECKING:
    from src.importing.maxroll.models import PlannerBoard


def test_paragon_extractor_returns_empty_for_missing_data() -> None:
    assert extract_maxroll_paragon_steps({}, {}) == []


@pytest.mark.parametrize(
    ("rotation", "expected_rotation", "expected_index"),
    [(0, "0°", 5), (1, "90°", 125), (2, "180°", 435), (3, "270°", 315)],
)
def test_paragon_extractor_reads_boards_and_rotates_nodes(
    rotation: int, expected_rotation: str, expected_index: int
) -> None:
    board: PlannerBoard = {"id": "Paragon_Barb_00", "glyph": "", "rotation": rotation, "nodes": {"5": 1}}

    [[result]] = extract_maxroll_paragon_steps(
        {"paragon": {"steps": [{"data": {"boards": [board]}}]}},
        {"paragonBoards": {"Paragon_Barb_00": {"name": "Starting Board"}}},
    )

    assert result["BoardId"] == "Paragon_Barb_00"
    assert result["Name"] == "barb-starting-board"
    assert result["Rotation"] == expected_rotation
    assert [index for index, node in enumerate(cast("list[bool]", result["Nodes"])) if node] == [expected_index]


@pytest.mark.parametrize(
    ("board_id", "glyph_id", "name", "glyph"),
    [
        ("Paragon_Sorc_01", "Rare_001", "sorc-burning-instinct", "sorc-exploit"),
        ("Paragon_Sorc_99", "Rare_999", "paragon-sorc-99", "sorc-rare-999"),
        ("Unknown_Board", "Rare_999", "unknown-board", "rare-999"),
    ],
)
def test_paragon_names_fall_back_to_ids(board_id: str, glyph_id: str, name: str, glyph: str) -> None:
    [[board]] = extract_maxroll_paragon_steps(
        {"paragon": {"steps": [{"data": {"boards": [{"id": board_id, "glyph": glyph_id}]}}]}},
        {
            "paragonBoards": {"Paragon_Sorc_01": {"name": "Burning Instinct"}},
            "paragonGlyphs": {"Rare_001": {"name": "Exploit"}},
        },
    )

    assert (board["Name"], board["Glyph"]) == (name, glyph)
