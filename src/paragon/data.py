import re
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSettings

from src.item.filter import Filter
from src.paragon.overlay.theme import BUILD_SOURCES, PLAYER_CLASSES
from src.paragon.transform import parse_rotation

if TYPE_CHECKING:
    from src.paragon.overlay.contracts import BuildRow, OverlaySettings
    from src.profiles import ParagonBoardModel


def _load_overlay_settings() -> OverlaySettings:
    qs = QSettings("d4lf", "ParagonOverlay")

    def parse_int(k: str) -> int | None:
        v = qs.value(k)
        return None if v is None else int(v)

    def parse_str(k: str) -> str | None:
        v = qs.value(k)
        return None if v is None else str(v)

    def parse_bool(k: str) -> bool | None:
        v = qs.value(k)
        # Windows QSettings stores booleans as strings.
        return None if v is None else str(v).lower() == "true"

    return {
        "cell_size": parse_int("cell_size"),
        "profile": parse_str("profile"),
        "build_name": parse_str("build_name"),
        "build_idx": parse_int("build_idx"),
        "board_idx": parse_int("board_idx"),
        "grid_x": parse_int("grid_x"),
        "grid_y": parse_int("grid_y"),
        "is_collapsed": parse_bool("is_collapsed"),
        "cell_size_collapsed": parse_int("cell_size_collapsed"),
        "grid_x_collapsed": parse_int("grid_x_collapsed"),
        "grid_y_collapsed": parse_int("grid_y_collapsed"),
        "grid_locked": parse_bool("grid_locked"),
        "gold_frames": parse_bool("gold_frames"),
    }


def _save_overlay_settings(values: OverlaySettings) -> None:
    qs = QSettings("d4lf", "ParagonOverlay")
    for k, v in values.items():
        qs.setValue(k, v)
    qs.sync()


def _clamp_int(v: int | None, lo: int, hi: int, default: int) -> int:
    return default if v is None else max(lo, min(hi, v))


def _format_build_display_name(raw_name: str) -> str:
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


def _resolve_build_index(
    builds: list[BuildRow], *, profile_name: str | None, build_name: str | None, fallback_idx: int | None
) -> int:
    idx = next((i for i, b in enumerate(builds) if (b["profile"], b["name"]) == (profile_name, build_name)), None)
    if idx is None:
        idx = next((i for i, b in enumerate(builds) if b["profile"] == profile_name), fallback_idx)
    return _clamp_int(idx, 0, len(builds) - 1, 0)


def load_builds() -> list[BuildRow]:
    builds: list[BuildRow] = []
    for pname, payload in Filter().get_paragon_filters().items():
        steps = payload.paragon_boards_list
        for idx in range(len(steps) - 1, -1, -1):
            sname = f"{payload.name} - Step {idx + 1}" if len(steps) > 1 else payload.name
            builds.append({"name": sname, "boards": steps[idx], "profile": pname})
    return builds


def format_board_display_text(board: ParagonBoardModel) -> str:
    name_parts = board.name.split("-", 1)
    class_slug = name_parts[0].strip().lower()
    readable_board = name_parts[-1].replace("-", " ").strip().title() or "?"
    glyph = board.glyph.strip().removeprefix(f"{class_slug}-")
    glyph_name = re.sub(r"[-_]+", " ", glyph).strip().title() or "No Glyph"
    return f"{class_slug.title()} - {readable_board} - {glyph_name} - {parse_rotation(board.rotation)}°"
