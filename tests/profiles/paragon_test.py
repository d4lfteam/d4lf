import json

import pytest
from pydantic import ValidationError

from src.paragon import NODES_LEN
from src.profiles import ParagonBoardModel, ParagonPayloadModel, ProfileModel

BOARD = {
    "Name": "Starting Board",
    "Glyph": "glyph_name",
    "Rotation": 90,
    "Nodes": [False] * NODES_LEN,
    "BoardId": "Paragon_Barb_00",
    "GlyphId": "glyph_1",
}
METADATA = {"Source": "https://example.invalid", "GeneratedAt": "2026-06-15 00:00:00 UTC", "Generator": "d4lf v0.0.0"}
ROTATION_ERROR = "Rotation must be one of 0, 90, 180, or 270 degrees"
NODES_ERROR = f"Nodes must contain exactly {NODES_LEN} values"


@pytest.mark.parametrize(("rotation", "expected"), [("180°", "180°"), (" 270 ", "270°"), (0, "0°")])
def test_board_normalizes_supported_rotations(rotation, expected) -> None:
    assert ParagonBoardModel.model_validate(BOARD | {"Rotation": rotation}).rotation == expected


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        *(({"Rotation": rotation}, ROTATION_ERROR) for rotation in (45, 360, "360°", -90, True, None)),
        ({"Name": "   "}, "Name must not be empty"),
        ({"Nodes": [False] * (NODES_LEN - 1)}, NODES_ERROR),
        ({"Nodes": [False] * (NODES_LEN + 1)}, NODES_ERROR),
        ({"Nodes": None}, "Input should be a valid list"),
        ({"UnknownField": True}, "Extra inputs are not permitted"),
    ],
)
def test_invalid_board_fails(overrides, message) -> None:
    with pytest.raises(ValidationError, match=message):
        ParagonBoardModel.model_validate(BOARD | overrides)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"Name": "Build Name", "ParagonBoardsList": []}, "ParagonBoardsList must not be empty"),
        ({"Name": "Build Name", "ParagonBoardsList": [[]]}, "ParagonBoardsList must not be empty"),
        ({"ParagonBoardsList": [[BOARD]]}, "Field required"),
        ({"Name": "Build Name", "ParagonBoardsList": [[BOARD]], "Unknown": 1}, "Extra inputs are not permitted"),
    ],
)
def test_invalid_payload_fails(payload, message) -> None:
    with pytest.raises(ValidationError, match=message):
        ParagonPayloadModel.model_validate(payload)


def test_board_requires_nodes() -> None:
    with pytest.raises(ValidationError, match="Field required"):
        ParagonBoardModel.model_validate({"Name": "Starting Board"})


@pytest.mark.parametrize("metadata", [{}, METADATA])
def test_profile_exports_paragon_aliases_without_null_metadata(metadata) -> None:
    payload = {"Name": "Build Name", **metadata, "ParagonBoardsList": [[BOARD]]}
    profile = ProfileModel(name="test", Paragon=payload)

    exported = json.loads(profile.model_dump_json(by_alias=True))["Paragon"]

    assert exported == {**payload, "ParagonBoardsList": [[BOARD | {"Rotation": "90°"}]]}
