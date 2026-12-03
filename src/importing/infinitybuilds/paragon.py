import dataclasses
from collections.abc import Mapping
from typing import TYPE_CHECKING

from src.importing.conversion import as_string_keyed_mapping, as_string_keyed_mapping_list, as_text
from src.importing.paragon import class_prefixed_slug
from src.importing.web import get_json_in_browser
from src.paragon import NODES_LEN
from src.paragon import class_slug_from_name as _class_slug_from_name
from src.paragon import rotation_info_quarter_turn as _rotation_info_quarter_turn
from src.paragon import transform_flat_index as _transform_flat_index

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonObject, JsonValue

INFINITYBUILDS_DATASETS_BASE_URL = "https://tools.infinitybuilds.gg/datasets/diablo4/en"


@dataclasses.dataclass
class InfinityBuildsParagonCatalog:
    board_labels: dict[str, str]
    glyph_labels: dict[str, str]


def _labels_by_id(data: JsonValue, key: str) -> dict[str, str]:
    entries = as_string_keyed_mapping_list(
        as_string_keyed_mapping(as_string_keyed_mapping(data).get("paragon")).get(key)
    )
    return {entry_id: as_text(entry.get("label")) for entry in entries if (entry_id := as_text(entry.get("id")))}


def fetch_infinitybuilds_paragon_catalog(driver: WebDriver) -> InfinityBuildsParagonCatalog:
    boards_data = get_json_in_browser(driver, f"{INFINITYBUILDS_DATASETS_BASE_URL}/paragon-boards.json")
    glyphs_data = get_json_in_browser(driver, f"{INFINITYBUILDS_DATASETS_BASE_URL}/glyphs.json")
    return InfinityBuildsParagonCatalog(
        board_labels=_labels_by_id(boards_data, "boards"), glyph_labels=_labels_by_id(glyphs_data, "glyphs")
    )


def extract_infinitybuilds_paragon_steps(
    paragon_data: JsonObject, catalog: InfinityBuildsParagonCatalog, class_name: str
) -> list[list[JsonObject]]:
    class_slug = _class_slug_from_name(class_name)
    raw_active_nodes = paragon_data.get("activeNodes")
    active_nodes = (
        [node for node in raw_active_nodes if isinstance(node, str)] if isinstance(raw_active_nodes, list) else []
    )
    raw_slots = paragon_data.get("slots")
    slots = [slot for slot in raw_slots if isinstance(slot, Mapping)] if isinstance(raw_slots, list) else []
    raw_glyphs = paragon_data.get("glyphs")
    glyphs: dict[str, str] = (
        {str(node_id): str(glyph_id) for node_id, glyph_id in raw_glyphs.items()}
        if isinstance(raw_glyphs, Mapping)
        else {}
    )
    rotation_by_board: dict[str, int] = {}
    for slot in slots:
        board_id = slot.get("boardId")
        rotation = slot.get("rotation", 0)
        if isinstance(board_id, str) and isinstance(rotation, (int, float)) and not isinstance(rotation, bool):
            rotation_by_board[board_id] = int(rotation)
    nodes_by_board: dict[str, list[int]] = {}
    board_order: list[str] = []
    for node_id in active_nodes:
        board_id, _, index_str = node_id.rpartition("::")
        if not board_id or not index_str.isdigit():
            continue
        if board_id not in nodes_by_board:
            nodes_by_board[board_id] = []
            board_order.append(board_id)
        nodes_by_board[board_id].append(int(index_str))
    ordered_board_ids = [board for board in board_order if board not in rotation_by_board] + [
        slot["boardId"] for slot in slots if isinstance(slot.get("boardId"), str) and slot["boardId"] in nodes_by_board
    ]
    boards_out: list[JsonObject] = []
    for board_id in ordered_board_ids:
        rotation = rotation_by_board.get(board_id, 0)
        nodes = [False] * NODES_LEN
        for loc in nodes_by_board.get(board_id, []):
            idx = _transform_flat_index(loc=loc, rotation=rotation)
            if 0 <= idx < NODES_LEN:
                nodes[idx] = True
        glyph_id = next((gid for node_id, gid in glyphs.items() if gid and node_id.startswith(f"{board_id}::")), None)
        boards_out.append(
            {
                "Name": class_prefixed_slug(str(catalog.board_labels.get(board_id) or board_id), class_slug),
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
