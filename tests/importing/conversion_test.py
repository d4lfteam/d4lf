import pytest

from src.importing.conversion import as_string_keyed_mapping, as_string_keyed_mapping_list, as_text, without_nulls


def test_conversion_helpers_replace_unexpected_types_with_empty_values() -> None:
    assert as_string_keyed_mapping({"name": 1}) == {"name": 1}
    assert as_string_keyed_mapping(None) == {}
    assert as_string_keyed_mapping_list([{"name": 1}, "ignored"]) == [{"name": 1}]
    assert as_string_keyed_mapping_list("ignored") == []
    assert as_text("value") == "value"


@pytest.mark.parametrize("value", [None, 7, False])
def test_as_text_rejects_non_string_remote_values(value: int | None) -> None:
    assert not as_text(value)


def test_without_nulls_drops_nested_nulls() -> None:
    assert without_nulls({"a": None, "b": [None, {"c": None, "d": 0}], "e": ""}) == {"b": [{"d": 0}], "e": ""}
