from src.importing.paragon import build_paragon_profile_payload


def test_build_paragon_profile_payload_returns_typed_model() -> None:
    payload = build_paragon_profile_payload(
        build_name="Build Name",
        source_url="https://example.invalid",
        paragon_boards_list=[
            [{"Name": "Starting Board", "Glyph": "glyph_name", "Rotation": 90, "Nodes": [False] * 441}]
        ],
    )

    assert payload.name == "Build Name"
    assert payload.source == "https://example.invalid"
    assert payload.paragon_boards_list[0][0].rotation == "90°"
