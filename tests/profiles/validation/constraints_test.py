from src.profiles.validation import constraints as validators


def test_validator_boundary_values() -> None:
    assert validators.validate_percent(100) == 100
    assert validators.validate_greater_affix_count(4) == 4
