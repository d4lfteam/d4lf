from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue


def as_string_keyed_mapping(value: JsonValue) -> JsonObject:
    return dict(value) if isinstance(value, Mapping) else {}


def as_string_keyed_mapping_list(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, Sequence) or isinstance(value, str):
        return []
    return [as_string_keyed_mapping(item) for item in value if isinstance(item, Mapping)]


def as_text(value: JsonValue) -> str:
    return value if isinstance(value, str) else ""


# Sites can store unset fields as null, which should count as missing.
def without_nulls(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {key: without_nulls(entry) for key, entry in value.items() if entry is not None}
    if isinstance(value, list):
        return [without_nulls(entry) for entry in value if entry is not None]
    return value
