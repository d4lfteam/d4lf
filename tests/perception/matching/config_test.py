import pytest

from src.perception.matching import SearchConfig


def test_search_config_defaults_to_parallel_first_search() -> None:
    config = SearchConfig()

    assert config.mode == "first"
    assert config.use_parallel
    assert config.threshold == pytest.approx(0.7)
