from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from src.importing.conversion import as_string_keyed_mapping
from src.importing.paragon import class_prefixed_slug
from src.paragon import GRID, NODES_LEN, class_slug_from_name, rotation_info_quarter_turn, transform_flat_index

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue


def _integer(value: JsonValue) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int | float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return 0
    return 0


def _allocated_nodes(value: JsonValue, rotation: int) -> list[bool]:
    nodes = [False] * NODES_LEN
    if not isinstance(value, Sequence) or isinstance(value, str):
        return nodes
    for raw_node in value:
        if not isinstance(raw_node, str):
            continue
        row, separator, column = raw_node.partition(",")
        if not separator or not row.strip().isdigit() or not column.strip().isdigit():
            continue
        row_index, column_index = int(row), int(column)
        if not 0 <= row_index < GRID or not 0 <= column_index < GRID:
            continue
        index = transform_flat_index(row_index * GRID + column_index, rotation)
        if 0 <= index < NODES_LEN:
            nodes[index] = True
    return nodes


def extract_paragon_steps(value: JsonValue, class_name: str) -> list[list[JsonObject]]:
    data = as_string_keyed_mapping(value)
    raw_boards = data.get("boards", value)
    if not isinstance(raw_boards, Sequence) or isinstance(raw_boards, str):
        return []
    class_slug = class_slug_from_name(class_name)
    boards: list[JsonObject] = []
    for raw_board in raw_boards:
        if not isinstance(raw_board, Mapping):
            continue
        board = as_string_keyed_mapping(raw_board)
        rotation = (_integer(board.get("rotation")) // 90) % 4
        board_id = str(board.get("boardId") or "")
        board_name = str(board.get("boardName") or board_id)
        glyph_id = str(board.get("glyphId") or "")
        glyph_name = str(board.get("glyphName") or glyph_id)
        if board_name.casefold() == "starter":
            board_name = "starting-board"
        boards.append(
            {
                "Name": class_prefixed_slug(board_name, class_slug),
                "Glyph": class_prefixed_slug(glyph_name, class_slug) if glyph_name else "",
                "Rotation": rotation_info_quarter_turn(rotation),
                "Nodes": _allocated_nodes(board.get("allocatedNodes"), rotation),
                "BoardId": board_id,
                "GlyphId": glyph_id or None,
            }
        )
    return [boards] if boards else []
