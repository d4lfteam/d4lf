import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSettings

from src.item.filter import Filter
from src.paragon.transform import parse_rotation

if TYPE_CHECKING:
    from src.profiles import ParagonBoardModel

PLAYER_CLASSES = {"barbarian", "druid", "necromancer", "rogue", "sorcerer", "spiritborn", "paladin", "warlock"}
BUILD_SOURCES = {"d4builds", "d4guides", "infinitybuilds", "maxroll", "mobalytics"}


@dataclass(slots=True)
class Build:
    profile: str
    name: str
    boards: list[ParagonBoardModel]


@dataclass(slots=True)
class GridView:
    x: int
    y: int
    cell_size: int
    min_cell_size: int
    max_cell_size: int

    def __post_init__(self) -> None:
        self.zoom(0)

    def zoom(self, delta: int) -> None:
        self.cell_size = max(self.min_cell_size, min(self.max_cell_size, self.cell_size + delta))


def full_view(x: int, y: int, scale: float) -> GridView:
    return GridView(x, y, round(24 * scale), 10, 80)


def compact_view(scale: float) -> GridView:
    return GridView(600, 300, round(16 * scale), 8, 50)


def _load_view(store: QSettings, suffix: str, default: GridView) -> GridView:
    return GridView(
        store.value(f"grid_x{suffix}", default.x, type=int),
        store.value(f"grid_y{suffix}", default.y, type=int),
        store.value(f"cell_size{suffix}", default.cell_size, type=int),
        default.min_cell_size,
        default.max_cell_size,
    )


class OverlaySettings:
    def __init__(self, full: GridView, compact: GridView) -> None:
        store = QSettings("d4lf", "ParagonOverlay")
        self.profile: str = store.value("profile", "", type=str)
        self.build_name: str = store.value("build_name", "", type=str)
        self.build_idx = 0
        self.board_idx: int = store.value("board_idx", 0, type=int)
        self.is_collapsed: bool = store.value("is_collapsed", defaultValue=False, type=bool)
        self.grid_locked: bool = store.value("grid_locked", defaultValue=False, type=bool)
        self.gold_frames: bool = store.value("gold_frames", defaultValue=False, type=bool)
        self.full = _load_view(store, "", full)
        self.compact = _load_view(store, "_collapsed", compact)

    @property
    def view(self) -> GridView:
        return self.compact if self.is_collapsed else self.full

    def save(self) -> None:
        store = QSettings("d4lf", "ParagonOverlay")
        for key in ("profile", "build_name", "board_idx", "is_collapsed", "grid_locked", "gold_frames"):
            store.setValue(key, getattr(self, key))
        for view, suffix in ((self.full, ""), (self.compact, "_collapsed")):
            store.setValue(f"grid_x{suffix}", view.x)
            store.setValue(f"grid_y{suffix}", view.y)
            store.setValue(f"cell_size{suffix}", view.cell_size)
        store.sync()

    def select(self, build: Build, build_idx: int, board_idx: int) -> None:
        self.profile = build.profile
        self.build_name = build.name
        self.build_idx = build_idx
        self.board_idx = board_idx

    def resolve_build(self, builds: list[Build]) -> int:
        for idx, build in enumerate(builds):
            if (build.profile, build.name) == (self.profile, self.build_name):
                return idx
        return next((idx for idx, build in enumerate(builds) if build.profile == self.profile), 0)


def load_builds() -> list[Build]:
    builds: list[Build] = []
    for profile, payload in Filter().get_paragon_filters().items():
        steps = payload.paragon_boards_list
        for number, boards in reversed(list(enumerate(steps, start=1))):
            name = f"{payload.name} - Step {number}" if len(steps) > 1 else payload.name
            builds.append(Build(profile, name, boards))
    return builds


def format_build_display_name(raw_name: str) -> str:
    text = raw_name.strip()

    step_suffix = ""
    if step_match := re.search(r"(\s+-\s+Step\s+\d+)\s*$", text, flags=re.IGNORECASE):
        step_suffix = step_match.group(1)
        text = text[: step_match.start()].rstrip()

    parts = [p for part in text.split("_") if (p := re.sub(r"\s+", " ", part).strip(" _-"))]
    if parts and parts[0].lower() in BUILD_SOURCES:
        parts = parts[1:]
    if parts and parts[0].lower() in PLAYER_CLASSES:
        parts = parts[1:]

    display_name = " ".join(parts) or re.sub(r"\s+", " ", text.replace("_", " ")).strip()
    return f"{display_name}{step_suffix}"


def format_board_display_text(board: ParagonBoardModel) -> str:
    name_parts = board.name.split("-", 1)
    class_slug = name_parts[0].strip().lower()
    readable_board = name_parts[-1].replace("-", " ").strip().title() or "?"
    glyph = board.glyph.strip().removeprefix(f"{class_slug}-")
    glyph_name = re.sub(r"[-_]+", " ", glyph).strip().title() or "No Glyph"
    return f"{class_slug.title()} - {readable_board} - {glyph_name} - {parse_rotation(board.rotation)}°"
