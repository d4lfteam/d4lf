import re
from typing import TYPE_CHECKING

from src.paragon import NODES_LEN, rotation_info_quarter_turn, slugify, transform_flat_index

if TYPE_CHECKING:
    from src.importing.maxroll.models import GameData, GameName, PlannerProfile
    from src.type_aliases import JsonObject


def _class_slug(board_id: str) -> str:
    match = re.match(r"^Paragon_([A-Za-z]+)_\d+$", board_id)
    return slugify(match[1]) if match else ""


def _board_slug(board_id: str, boards: dict[str, GameName]) -> str:
    class_slug = _class_slug(board_id)
    if class_slug and board_id in boards:
        return f"{class_slug}-{slugify(boards[board_id]['name'])}"
    return slugify(board_id)


def _glyph_slug(glyph_id: str, board_id: str, glyphs: dict[str, GameName]) -> str:
    name = slugify(glyphs[glyph_id]["name"] if glyph_id in glyphs else glyph_id)
    class_slug = _class_slug(board_id)
    return f"{class_slug}-{name}" if class_slug else name


def extract_maxroll_paragon_steps(profile: PlannerProfile, game_data: GameData) -> list[list[JsonObject]]:
    board_data = game_data.get("paragonBoards", {})
    glyph_data = game_data.get("paragonGlyphs", {})
    steps_out: list[list[JsonObject]] = []
    for step in profile.get("paragon", {}).get("steps", []):
        boards_out: list[JsonObject] = []
        for board in step["data"]["boards"]:
            board_id, glyph_id, rotation = board["id"], board.get("glyph", ""), board.get("rotation", 0)
            nodes = [False] * NODES_LEN
            for loc in board.get("nodes", {}):
                nodes[transform_flat_index(loc=int(loc), rotation=rotation)] = True
            boards_out.append(
                {
                    "Name": _board_slug(board_id, board_data),
                    "Glyph": _glyph_slug(glyph_id, board_id, glyph_data) if glyph_id else "",
                    "Rotation": rotation_info_quarter_turn(rotation),
                    "Nodes": nodes,
                    "BoardId": board_id,
                    "GlyphId": glyph_id,
                }
            )
        if boards_out:
            steps_out.append(boards_out)
    return steps_out
