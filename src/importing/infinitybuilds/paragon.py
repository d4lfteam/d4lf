import dataclasses
from typing import TYPE_CHECKING, cast

from src.importing.paragon import class_prefixed_slug
from src.importing.web import get_json_in_browser
from src.paragon import NODES_LEN
from src.paragon import class_slug_from_name as _class_slug_from_name
from src.paragon import rotation_info_quarter_turn as _rotation_info_quarter_turn
from src.paragon import transform_flat_index as _transform_flat_index

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.infinitybuilds.models import ParagonData
    from src.type_aliases import JsonObject

INFINITYBUILDS_DATASETS_BASE_URL = "https://tools.infinitybuilds.gg/datasets/diablo4/en"


@dataclasses.dataclass
class InfinityBuildsParagonCatalog:
    board_labels: dict[str, str]
    glyph_labels: dict[str, str]


def _fetch_labels(driver: WebDriver, dataset: str, key: str) -> dict[str, str]:
    data = get_json_in_browser(driver, f"{INFINITYBUILDS_DATASETS_BASE_URL}/{dataset}.json")
    entries = cast("dict[str, dict[str, list[dict[str, str]]]]", data)["paragon"][key]
    return {entry["id"]: entry.get("label", "") for entry in entries}


def fetch_infinitybuilds_paragon_catalog(driver: WebDriver) -> InfinityBuildsParagonCatalog:
    return InfinityBuildsParagonCatalog(
        board_labels=_fetch_labels(driver, "paragon-boards", "boards"),
        glyph_labels=_fetch_labels(driver, "glyphs", "glyphs"),
    )


def extract_infinitybuilds_paragon_steps(
    paragon_data: ParagonData, catalog: InfinityBuildsParagonCatalog, class_name: str
) -> list[list[JsonObject]]:
    class_slug = _class_slug_from_name(class_name)
    slots = paragon_data.get("slots", [])
    glyphs = paragon_data.get("glyphs", {})
    rotation_by_board = {slot["boardId"]: slot.get("rotation", 0) for slot in slots}
    nodes_by_board: dict[str, list[int]] = {}
    for node_id in paragon_data.get("activeNodes", []):
        board_id, _, index = node_id.rpartition("::")
        nodes_by_board.setdefault(board_id, []).append(int(index))
    ordered_board_ids = [board for board in nodes_by_board if board not in rotation_by_board] + [
        slot["boardId"] for slot in slots if slot["boardId"] in nodes_by_board
    ]
    boards_out: list[JsonObject] = []
    for board_id in ordered_board_ids:
        rotation = rotation_by_board.get(board_id, 0)
        nodes = [False] * NODES_LEN
        for loc in nodes_by_board[board_id]:
            nodes[_transform_flat_index(loc=loc, rotation=rotation)] = True
        glyph_id = next(
            (gid for node_id, gid in glyphs.items() if gid is not None and node_id.startswith(f"{board_id}::")), None
        )
        boards_out.append(
            {
                "Name": class_prefixed_slug(catalog.board_labels.get(board_id) or board_id, class_slug),
                "Glyph": class_prefixed_slug(catalog.glyph_labels.get(glyph_id) or glyph_id, class_slug)
                if glyph_id is not None
                else "",
                "Rotation": _rotation_info_quarter_turn(rotation),
                "Nodes": nodes,
                "BoardId": board_id,
                "GlyphId": glyph_id,
            }
        )
    return [boards_out] if boards_out else []
