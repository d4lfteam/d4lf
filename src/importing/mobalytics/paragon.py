import re
from typing import TYPE_CHECKING, TypedDict, cast

from src.importing.filters import PLAYER_CLASSES
from src.paragon import NODES_LEN
from src.paragon import rotation_info_degrees as _rotation_info_degrees
from src.paragon import transform_xy as _transform_xy

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.type_aliases import JsonObject, JsonValue


class _Slug(TypedDict):
    slug: str


class _Board(TypedDict, total=False):
    board: _Slug
    glyph: _Slug | None
    rotation: int


def _fix_starting_board_slug(board_slug: str) -> str:
    for player_class in PLAYER_CLASSES:
        board_slug = board_slug.replace(f"{player_class}-starter-board", f"{player_class}-starting-board")
    return board_slug


def extract_mobalytics_paragon_steps(paragon_data: Mapping[str, JsonValue]) -> list[list[JsonObject]]:
    node_slugs = [node["slug"] for node in cast("list[_Slug]", paragon_data.get("nodes", []))]
    boards_out: list[JsonObject] = []
    for board in cast("list[_Board]", paragon_data.get("boards", [])):
        node_board_slug = board["board"]["slug"]
        board_slug = _fix_starting_board_slug(node_board_slug)
        rotation = board.get("rotation", 0)
        node_regex = re.compile(rf"(?:{re.escape(node_board_slug)}|{re.escape(board_slug)})-x(\d+)-y(\d+)")
        nodes = [False] * NODES_LEN
        for slug in node_slugs:
            if match := node_regex.fullmatch(slug):
                nodes[_transform_xy(x=int(match.group(1)), y=int(match.group(2)), rotation_deg=rotation)] = True
        boards_out.append(
            {
                "Name": board_slug,
                "Glyph": glyph["slug"] if (glyph := board.get("glyph")) else "",
                "Rotation": _rotation_info_degrees(rotation),
                "Nodes": nodes,
            }
        )
    return [boards_out] if boards_out else []
