from typing import TYPE_CHECKING

import pytest

from src.paragon import NODES_LEN
from src.paragon.overlay.data import (
    Build,
    OverlaySettings,
    compact_view,
    format_board_display_text,
    format_build_display_name,
    full_view,
    load_builds,
)
from src.profiles import ParagonBoardModel

if TYPE_CHECKING:
    from pathlib import Path


def test_board_text_shows_class_board_glyph_and_rotation() -> None:
    board = ParagonBoardModel(
        name="barbarian-starting-board", glyph="barbarian-hemorrhage", rotation="0°", nodes=[False] * NODES_LEN
    )

    assert format_board_display_text(board) == "Barbarian - Starting Board - Hemorrhage - 0°"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("maxroll_Barbarian_Whirl  Wind_Endgame - Step 2", "Whirl Wind Endgame - Step 2"),
        ("My build", "My build"),
        ("d4builds_rogue", "d4builds rogue"),
    ],
)
def test_build_name_drops_source_and_class_but_never_becomes_empty(name: str, expected: str) -> None:
    assert format_build_display_name(name) == expected


@pytest.mark.usefixtures("profiles")
def test_builds_list_the_latest_step_first() -> None:
    builds = load_builds()

    assert [(build.profile, build.name, len(build.boards)) for build in builds] == [
        ("zeta", "maxroll_rogue_Long_Name - Step 2", 2),
        ("zeta", "maxroll_rogue_Long_Name - Step 1", 1),
        ("alpha", "Solo", 2),
    ]


def test_saved_build_is_found_by_identity_then_profile_then_first(settings_path: Path) -> None:
    settings = OverlaySettings(full_view(1, 2, 1), compact_view(1))
    settings.select(Build("b", "two", []), 9, 0)

    assert settings.resolve_build([Build("a", "two", []), Build("b", "one", []), Build("b", "two", [])]) == 2
    assert settings.resolve_build([Build("a", "two", []), Build("b", "one", [])]) == 1
    assert settings.resolve_build([Build("a", "one", []), Build("c", "two", [])]) == 0


def test_settings_round_trip_and_clamp_cell_sizes(settings_path: Path) -> None:
    settings = OverlaySettings(full_view(1, 2, 1.5), compact_view(1.5))
    assert (settings.full.x, settings.full.y, settings.full.cell_size) == (1, 2, 36)
    assert (settings.compact.x, settings.compact.y, settings.compact.cell_size) == (600, 300, 24)

    settings.is_collapsed = settings.gold_frames = True
    settings.full.x, settings.full.cell_size, settings.compact.cell_size = -7, 500, 1
    settings.save()
    restored = OverlaySettings(full_view(1, 2, 1), compact_view(1))

    assert restored.is_collapsed
    assert restored.gold_frames
    assert not restored.grid_locked
    assert (restored.full.x, restored.full.cell_size, restored.compact.cell_size) == (-7, 80, 8)
