from typing import TYPE_CHECKING

from src.importing.d2core.errors import OPTIONAL_ENTRY_JOIN
from src.importing.paragon import class_prefixed_slug
from src.paragon import GRID, NODES_LEN, class_slug_from_name, rotation_info_quarter_turn, transform_flat_index

if TYPE_CHECKING:
    from src.importing.d2core.catalog import ParagonCatalog, Warn
    from src.importing.d2core.planner import PlannerVariant
    from src.type_aliases import JsonObject


def normalize_paragon(
    planned: PlannerVariant, *, class_name: str, catalog: ParagonCatalog, warn: Warn
) -> list[list[JsonObject]]:
    class_slug = class_slug_from_name(class_name)
    result: list[JsonObject] = []
    for board_key, board in sorted(planned.paragon.items(), key=lambda item: item[1].index):
        if board.deleted:
            continue
        if (record := catalog.board.get(board_key)) is None:
            warn(OPTIONAL_ENTRY_JOIN, "paragon", board_key)
            continue
        # The catalog can be from a newer game version than the build, so skip nodes that no longer match it.
        locations = {
            f"{row}_{column}_{node}": row * GRID + column
            for row, cells in enumerate(record.data)
            for column, node in enumerate(cells.split(","))
        }
        nodes = [False] * NODES_LEN
        for entry in board.data:
            if entry in locations:
                nodes[transform_flat_index(locations[entry], board.rotate % 4)] = True
            else:
                warn(OPTIONAL_ENTRY_JOIN, "paragon", entry.split("_", 2)[-1])
        glyph_id = next(iter(board.glyph.values()), "")
        glyph = catalog.glyph.get(glyph_id)
        result.append(
            {
                "Name": class_prefixed_slug(record.name, class_slug),
                "Glyph": class_prefixed_slug(glyph.name, class_slug) if glyph is not None else "",
                "Rotation": rotation_info_quarter_turn(board.rotate),
                "Nodes": nodes,
                "BoardId": board_key,
                "GlyphId": glyph_id,
            }
        )
    return [result] if result else []
