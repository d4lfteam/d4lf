import pytest
from pydantic import ValidationError

from src.profiles import AffixFilterCountModel, AffixFilterModel, AspectUniqueFilterModel


@pytest.mark.parametrize(
    ("data", "value"),
    [("all_stats", None), (["all_stats"], None), (["all_stats", 50], 50), ({"name": "all_stats", "value": 50}, 50)],
)
def test_affix_accepts_text_list_and_mapping(data, value) -> None:
    model = AffixFilterModel.model_validate(data)
    assert (model.name, model.value) == ("all_stats", value)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "list cannot be empty or larger than 2 items"),
        (["all_stats", 50, 100], "list cannot be empty or larger than 2 items"),
        (123, "must be str or list"),
        ("invalid_affix_name_123", "affix invalid_affix_name_123 does not exist"),
        ({"name": "all_stats", "minPercentOfAffix": 150}, "must be less than or equal to 100"),
        ({"name": "all_stats", "value": 50, "minPercentOfAffix": 80}, "value and minPercentOfAffix cannot both be set"),
    ],
)
def test_invalid_affix_fails(data, message) -> None:
    with pytest.raises(ValidationError, match=message):
        AffixFilterModel.model_validate(data)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("invalid_aspect_name_123", "aspect invalid_aspect_name_123 does not exist"),
        (
            {"name": "ancients_oath", "value": 50, "minPercentOfAspect": 80},
            "value and minPercentOfAspect cannot both be set",
        ),
    ],
)
def test_invalid_unique_aspect_fails(data, message) -> None:
    with pytest.raises(ValidationError, match=message):
        AspectUniqueFilterModel.model_validate(data)


def test_counts_default_to_every_affix_without_being_marked_as_set() -> None:
    pool = AffixFilterCountModel.model_validate({"count": ["all_stats", "maximum_life"]})
    assert (pool.min_count, pool.max_count) == (2, 2)
    assert pool.model_fields_set == {"count"}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"count": []}, "count must not be empty"),
        ({"count": ["all_stats"], "minCount": 3, "maxCount": 2}, "minCount must be smaller than maxCount"),
    ],
)
def test_invalid_counts_fail(data, message) -> None:
    with pytest.raises(ValidationError, match=message):
        AffixFilterCountModel.model_validate(data)
