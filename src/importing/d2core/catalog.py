import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import TYPE_CHECKING, cast
from urllib.parse import urlsplit

import httpx2

from src.importing.d2core.errors import EQUIPMENT_CATALOG, D2CoreCatalogError
from src.item import Affix, AffixType
from src.perception import clean_str, correct_name

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
Warn = Callable[[str, str, str, str], None]
CATALOG_HOST = "cloudstorage.d2core.com"
CATALOG_PATH_SEGMENT_COUNT = 5
CATALOG_ATTEMPTS = 3
CATALOG_TIMEOUT = 10.0
TALISMAN_COLLECTIONS = ("charm", "seal", "itemSets", "affixes")
CATALOG_COLLECTION_MISSING = "catalog collection must be a list or object"
CATALOG_RECORD_MISSING_KEY = "catalog record missing stable key"
CATALOG_URL_INVALID = "catalog URL is not a versioned English d2core catalog"


def fetch_catalog(url: str) -> JsonValue:
    response = httpx2.get(url, timeout=CATALOG_TIMEOUT)
    response.raise_for_status()
    return cast("JsonValue", response.json())


@dataclass(slots=True)
class CatalogStore:
    version: str
    fetch: Callable[[str], JsonValue] = fetch_catalog
    sleeper: Callable[[float], None] = time.sleep
    data: dict[str, JsonObject] = field(default_factory=dict)

    def load(self, kind: str) -> JsonObject:
        if kind in self.data:
            return self.data[kind]
        url = catalog_url(self.version, kind)
        last_error: Exception | None = None
        for attempt in range(CATALOG_ATTEMPTS):
            try:
                checked = validate_catalog(kind, self.fetch(url))
            except (httpx2.HTTPError, OSError, TimeoutError, ValueError) as error:
                last_error = error
                if not _retryable(error):
                    break
                if attempt + 1 < CATALOG_ATTEMPTS:
                    self.sleeper(0.05 * (2**attempt))
            else:
                self.data[kind] = checked
                return checked
        detail = f"Unable to fetch the d2core {kind} catalog"
        raise D2CoreCatalogError(EQUIPMENT_CATALOG, detail, context={"catalog": kind}) from last_error


def catalog_url(version: str, kind: str) -> str:
    return f"https://{CATALOG_HOST}/data/d4/{version}/{kind}_enUS.json?env=prod&v=8"


def validate_catalog(kind: str, value: JsonValue) -> JsonObject:
    source = cast("Mapping[str, JsonValue]", value) if isinstance(value, Mapping) else {}
    match kind:
        case "affix" if isinstance(source.get("affix"), list):
            return {kind: _index_records(source["affix"])}
        case "uniqueItem" | "aspect":
            return {kind: _index_records(value)}
        case "talisman" if all(isinstance(source.get(key), (dict, list)) for key in TALISMAN_COLLECTIONS):
            affixes = source["affixes"]
            if not isinstance(affixes, Mapping):
                message = "talisman affix collections missing"
                raise ValueError(message)
            indexed: JsonObject = {key: _index_records(source[key]) for key in TALISMAN_COLLECTIONS[:-1]}
            indexed["affixes"] = {str(category): _index_records(records) for category, records in affixes.items()}
            return indexed
        case "paragon" if any(_valid_paragon_class(item) for item in source.values()):
            return {str(key): item for key, item in source.items()}
        case _:
            message = f"{kind} collections missing"
            raise ValueError(message)


def _index_records(records: JsonValue) -> JsonObject:
    if isinstance(records, Mapping):
        source = cast("Mapping[str, JsonValue]", records)
        return {str(key): value for key, value in source.items()}
    if not isinstance(records, list):
        raise ValueError(CATALOG_COLLECTION_MISSING)
    result: JsonObject = {}
    for record in records:
        if not isinstance(record, Mapping) or not bool(record.get("key")):
            raise ValueError(CATALOG_RECORD_MISSING_KEY)
        source = cast("Mapping[str, JsonValue]", record)
        result[str(source["key"])] = {str(key): value for key, value in source.items()}
    return result


def is_catalog_url(url: str) -> bool:
    parts = urlsplit(url)
    path = parts.path.split("/")
    return (
        parts.scheme.casefold() == "https"
        and parts.hostname == CATALOG_HOST
        and len(path) == CATALOG_PATH_SEGMENT_COUNT
        and path[1:3] == ["data", "d4"]
        and bool(path[3])
        and path[4].casefold().endswith("_enus.json")
    )


def observed_catalog_version(url: str) -> str:
    if not is_catalog_url(url):
        raise ValueError(CATALOG_URL_INVALID)
    return urlsplit(url).path.split("/")[3]


def canonical_catalog_name(record: Mapping[str, JsonValue], mapping: Mapping[str, JsonValue]) -> str | None:
    for value in (record.get("key"), record.get("name"), record.get("engName")):
        normalized = correct_name(str(value or ""))
        if normalized in mapping:
            return normalized
        key_match = next((key for key in mapping if correct_name(str(key)) == normalized), None)
        if key_match is not None:
            return key_match
        match = next((key for key, label in mapping.items() if correct_name(str(label)) == normalized), None)
        if match is not None:
            return match
    return None


def canonical_affix_name(record: Mapping[str, JsonValue], mapping: Mapping[str, JsonValue]) -> str | None:
    description = record.get("desc")
    if not isinstance(description, str):
        return None
    normalized = correct_name(clean_str(description))
    if normalized in mapping:
        return normalized
    return next((key for key, label in mapping.items() if correct_name(str(label)) == normalized), None)


def _valid_paragon_class(value: JsonValue) -> bool:
    return isinstance(value, Mapping) and all(isinstance(value.get(key), Mapping) for key in ("board", "node", "glyph"))


def _retryable(error: Exception) -> bool:
    if isinstance(error, ValueError):
        return False
    if isinstance(error, httpx2.HTTPStatusError):
        status = error.response.status_code
        return status in {408, 429} or status >= HTTPStatus.INTERNAL_SERVER_ERROR
    return True


def build_mod_affix(
    mod: Mapping[str, JsonValue],
    record: Mapping[str, JsonValue] | None,
    mapping: Mapping[str, JsonValue],
    import_greater_affixes: bool,
) -> Affix | None:
    name = None if record is None else canonical_affix_name(record, mapping)
    if name is None:
        return None
    return Affix(
        name=name, type=AffixType.greater if import_greater_affixes and mod.get("greater") is True else AffixType.normal
    )
