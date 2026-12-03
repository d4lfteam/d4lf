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


def transform_flat_index(loc: int, rotation: int) -> int:
    # Maxroll and InfinityBuilds use the same zero-based 21x21 grid and quarter-turn rotation as Diablo4Companion.
    x, y = loc % GRID, loc // GRID
    match rotation:
        case 1:
            return x * GRID + GRID - 1 - y
        case 2:
            return (GRID - 1 - y) * GRID + GRID - 1 - x
        case 3:
            return (GRID - 1 - x) * GRID + y
        case _:
            return loc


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


def nodes_to_grid(nodes: list[bool]) -> list[list[bool]]:
    return [nodes[y * GRID : (y + 1) * GRID] for y in range(GRID)]
