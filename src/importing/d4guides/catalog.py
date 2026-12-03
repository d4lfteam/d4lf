import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import TYPE_CHECKING, cast
from urllib.parse import urlencode

import httpx2

from src.importing.conversion import as_string_keyed_mapping
from src.importing.web import HEADERS

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
BASE_URL = "https://d4guides.gg/api/v1"


def _get_optional(url: str) -> httpx2.Response:
    for _ in range(2):
        try:
            response = httpx2.get(url, headers=HEADERS)
        except httpx2.RequestError:
            continue
        if response.status_code == HTTPStatus.OK:
            return response
    raise ConnectionError


def _objects(value: JsonValue) -> list[JsonObject]:
    if not isinstance(value, Sequence) or isinstance(value, str):
        return []
    return [as_string_keyed_mapping(item) for item in value if isinstance(item, Mapping)]


def _identifier(entry: JsonObject, resource: str) -> str | None:
    value = entry.get("id") or entry.get(f"{resource.removesuffix('s')}_id")
    return str(value) if value is not None else None


class D4GuidesCatalogs:
    def __init__(self, class_id: str) -> None:
        self._class_id = class_id
        self._entries: dict[str, dict[str, JsonObject]] = {}

    def item(self, item_id: str) -> JsonObject:
        if "items" not in self._entries:
            query = urlencode({"class_id": self._class_id, "lang": "en"})
            self._entries["items"] = self._load("items", f"{BASE_URL}/items.php?{query}")
        return self._entries["items"].get(item_id, {})

    def resource(self, resource: str) -> dict[str, JsonObject]:
        if resource not in self._entries:
            query = urlencode({"resource": resource})
            self._entries[resource] = self._load(resource, f"{BASE_URL}/talisman.php?{query}")
        return self._entries[resource]

    @staticmethod
    def _load(resource: str, url: str) -> dict[str, JsonObject]:
        try:
            response = cast("JsonObject", _get_optional(url).json())
        except ConnectionError, TypeError, ValueError:
            LOGGER.warning("Could not load the D4Guides %s catalog; supported fallback data will be used.", resource)
            return {}
        data = response.get("data")
        envelope = as_string_keyed_mapping(data)
        values = envelope.get(resource) if envelope else data
        entries = _objects(values)
        return {identifier: entry for entry in entries if (identifier := _identifier(entry, resource)) is not None}
