from typing import cast

from src.importing.d2core.catalog import ParagonCatalog
from src.importing.d2core.paragon import normalize_paragon
from src.importing.d2core.planner import PlannerVariant


def test_paragon_joins_boards_nodes_and_glyphs_in_index_order() -> None:
    planned = PlannerVariant.model_validate(
        {
            "paragon": {
                "second": {"index": 2, "rotate": 1, "data": ["0_0_node", "0_1_old_node"], "glyph": {"0_0": "glyph"}},
                "first": {"index": 1, "data": ["0_1_other"], "glyph": {"0_0": "gone"}},
                "deleted": {"deleted": True},
                "missing": {"index": 3},
            }
        }
    )
    catalog = ParagonCatalog.model_validate(
        {
            "board": {
                "first": {"name": "Start", "data": ["node,other"]},
                "second": {"name": "Next Board", "data": ["node,other"]},
            },
            "glyph": {"glyph": {"name": "Exploit"}},
        }
    )
    warnings: list[tuple[str, str, str]] = []

    [[first, second]] = normalize_paragon(
        planned, class_name="Barbarian", catalog=catalog, warn=lambda *warning: warnings.append(warning)
    )

    assert (first["Name"], first["Rotation"]) == ("barbarian-start", "0°")
    assert (first["GlyphId"], first["Glyph"]) == ("gone", "")
    assert (second["Name"], second["Rotation"]) == ("barbarian-next-board", "90°")
    assert (second["GlyphId"], second["Glyph"]) == ("glyph", "barbarian-exploit")
    allocated = [
        [index for index, node in enumerate(cast("list[bool]", board["Nodes"])) if node] for board in (first, second)
    ]
    assert allocated == [[1], [20]]
    assert warnings == [("D2C-W120", "paragon", "old_node"), ("D2C-W120", "paragon", "missing")]
