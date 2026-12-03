from src.importing.maxroll.paragon import extract_maxroll_paragon_steps


def test_maxroll_paragon_extractor_returns_empty_for_missing_data() -> None:
    assert extract_maxroll_paragon_steps({}, {}) == []


def test_maxroll_paragon_extractor_reads_boards_nested_in_step_data() -> None:
    board = {"id": "Paragon_Barb_00", "glyph": "", "rotation": 0, "nodes": {"5": 1}}

    steps = extract_maxroll_paragon_steps({"paragon": {"steps": [{"data": {"boards": [board]}}]}}, {})

    assert [step_board["BoardId"] for step_board in steps[0]] == ["Paragon_Barb_00"]
