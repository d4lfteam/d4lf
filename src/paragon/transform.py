import re

GRID = 21
NODES_LEN = GRID * GRID


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.strip().lower()).strip("-")


def class_slug_from_name(class_name: str) -> str:
    class_name = class_name.strip().lower()
    if class_name == "unknown":
        return ""
    return re.sub(r"[^a-z0-9\-]", "", re.sub(r"[\s_]+", "-", class_name))


def prefix_with_class_slug(slug: str, class_slug: str) -> str:
    if not slug or not class_slug or slug.startswith(f"{class_slug}-"):
        return slug
    return f"{class_slug}-{slug}"


def rotation_info_quarter_turn(rot: int) -> str:
    return {0: "0°", 1: "90°", 2: "180°", 3: "270°"}.get(rot, "?°")


def rotation_info_degrees(rot: int) -> str:
    return {0: "0°", 90: "90°", 180: "180°", 270: "270°"}.get(rot % 360, "?°")


def parse_rotation(rot_str: str) -> int:
    m = re.search(r"(\d+)", rot_str)
    deg = int(m.group(1)) % 360 if m else 0
    return deg if deg in (0, 90, 180, 270) else 0


def transform_xy(x: int, y: int, rotation_deg: int) -> int:
    # D4Builds uses 1-based r/c coordinates and Mobalytics uses 1-based x/y coordinates.
    match rotation_deg % 360:
        case 0:
            return (y - 1) * GRID + x - 1
        case 90:
            return (x - 1) * GRID + GRID - y
        case 180:
            return (GRID - y) * GRID + GRID - x
        case 270:
            return (GRID - x) * GRID + y - 1
        case _:
            return y * GRID + x


def nodes_to_grid[T](nodes: list[T], rotation: int = 0) -> list[list[T]]:
    match rotation:
        case 1:
            return [nodes[x::GRID] for x in range(GRID - 1, -1, -1)]
        case 2:
            return [nodes[y * GRID : (y + 1) * GRID][::-1] for y in range(GRID - 1, -1, -1)]
        case 3:
            return [nodes[x::-GRID] for x in range(NODES_LEN - GRID, NODES_LEN)]
        case _:
            return [nodes[y * GRID : (y + 1) * GRID] for y in range(GRID)]


# Sparse planner imports map source indices to destinations without rotating each whole board.
_ROTATIONS = {
    turn: tuple(index for row in nodes_to_grid(list(range(NODES_LEN)), turn) for index in row) for turn in (1, 2, 3)
}


def transform_flat_index(loc: int, rotation: int) -> int:
    indices = _ROTATIONS.get(rotation)
    return indices[loc] if indices is not None else loc
