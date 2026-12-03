from typing import TYPE_CHECKING, TypedDict

from src.importing.paragon import class_prefixed_slug
from src.paragon import GRID, NODES_LEN, class_slug_from_name, rotation_info_degrees, transform_flat_index

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


class ParagonBoard(TypedDict):
    boardName: str
    rotation: int
    glyphName: str | None
    allocatedNodes: list[str]


def paragon_steps(boards: list[ParagonBoard], class_name: str) -> list[list[JsonObject]]:
    class_slug = class_slug_from_name(class_name)
    result: list[JsonObject] = []
    for board in boards:
        nodes = [False] * NODES_LEN
        for node in board["allocatedNodes"]:
            row, column = node.split(",")
            nodes[transform_flat_index(int(row) * GRID + int(column), board["rotation"] // 90)] = True
        name = "starting-board" if board["boardName"] == "Starter" else board["boardName"]
        result.append(
            {
                "Name": class_prefixed_slug(name, class_slug),
                "Glyph": class_prefixed_slug(board["glyphName"], class_slug) if board["glyphName"] is not None else "",
                "Rotation": rotation_info_degrees(board["rotation"]),
                "Nodes": nodes,
            }
        )
    return [result] if result else []
