from typing import TYPE_CHECKING, TypedDict, cast

from src.importing.paragon import maxroll_board_slug, maxroll_glyph_slug
from src.paragon import NODES_LEN
from src.paragon import rotation_info_quarter_turn as _rotation_info_quarter_turn
from src.paragon import transform_flat_index as _transform_flat_index

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


class _Board(TypedDict, total=False):
    id: str
    glyph: str
    rotation: int
    nodes: dict[str, int]


class _StepData(TypedDict):
    boards: list[_Board]


class _Step(TypedDict):
    data: _StepData | list[_Board]


def extract_maxroll_paragon_steps(active_profile: JsonObject, mapping_data: JsonObject) -> list[list[JsonObject]]:
    steps = cast("dict[str, list[_Step]]", active_profile.get("paragon", {})).get("steps", [])
    board_data = cast("JsonObject", mapping_data.get("paragonBoards", {}))
    glyph_data = cast("JsonObject", mapping_data.get("paragonGlyphs", {}))
    steps_out: list[list[JsonObject]] = []
    for step in steps:
        boards_out: list[JsonObject] = []
        data = step["data"]
        for board in data if isinstance(data, list) else data["boards"]:
            board_id, glyph_id, rotation = board["id"], board.get("glyph", ""), board.get("rotation", 0)
            nodes = [False] * NODES_LEN
            for loc in board.get("nodes", {}):
                nodes[_transform_flat_index(loc=int(loc), rotation=rotation)] = True
            boards_out.append(
                {
                    "Name": maxroll_board_slug(board_id, board_data),
                    "Glyph": maxroll_glyph_slug(glyph_id, board_id, glyph_data) if glyph_id else "",
                    "Rotation": _rotation_info_quarter_turn(rotation),
                    "Nodes": nodes,
                    "BoardId": board_id,
                    "GlyphId": glyph_id,
                }
            )
        if boards_out:
            steps_out.append(boards_out)
    return steps_out
