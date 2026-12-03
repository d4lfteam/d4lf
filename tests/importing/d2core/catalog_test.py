from typing import TYPE_CHECKING, cast

import httpx2
import pytest

from src.importing.d2core.catalog import CatalogStore, is_catalog_url, observed_catalog_version, validate_catalog
from src.importing.d2core.errors import D2CoreCatalogError

if TYPE_CHECKING:
    from src.type_aliases import JsonValue


def test_talisman_catalog_indexes_nested_affixes() -> None:
    catalog = validate_catalog(
        "talisman",
        {
            "charm": [{"key": "charm-key"}],
            "seal": [{"key": "seal-key"}],
            "itemSets": {"set-key": {"name": "Set"}},
            "affixes": {"charm": [{"key": "charm-affix"}], "seal": [{"key": "seal-affix"}]},
        },
    )
    charms = cast("dict[str, dict[str, JsonValue]]", catalog["charm"])
    affixes = cast("dict[str, dict[str, dict[str, JsonValue]]]", catalog["affixes"])
    assert charms["charm-key"]["key"] == "charm-key"
    assert affixes["seal"]["seal-affix"]["key"] == "seal-affix"


def test_catalog_schema_failure_is_not_retried() -> None:
    calls: list[str] = []

    def fetch(url: str) -> JsonValue:
        calls.append(url)
        return {"not": "an affix catalog"}

    store = CatalogStore(version="v1", fetch=fetch, sleeper=lambda _: None)
    with pytest.raises(D2CoreCatalogError):
        store.load("affix")
    assert calls == ["https://cloudstorage.d2core.com/data/d4/v1/affix_enUS.json?env=prod&v=8"]


def test_catalog_requests_are_bounded_to_three_attempts_and_ten_seconds(mocker) -> None:
    get = mocker.patch(
        "src.importing.d2core.catalog.httpx2.get",
        side_effect=httpx2.ConnectError("offline", request=httpx2.Request("GET", "https://example.invalid")),
    )
    sleeps: list[float] = []
    store = CatalogStore(version="v1", sleeper=sleeps.append)

    with pytest.raises(D2CoreCatalogError):
        store.load("affix")

    assert [call.kwargs["timeout"] for call in get.call_args_list] == [10.0, 10.0, 10.0]
    assert sleeps == [0.05, 0.1]


def test_paragon_catalog_requires_board_node_and_glyph_collections() -> None:
    with pytest.raises(ValueError, match="paragon collections missing"):
        validate_catalog("paragon", {"Druid": {"board": {}}})
    catalog = validate_catalog("paragon", {"Druid": {"board": {}, "node": {}, "glyph": {}}})
    assert "Druid" in catalog


def test_catalog_url_must_be_versioned_english_catalog() -> None:
    url = "https://cloudstorage.d2core.com/data/d4/v1/affix_enUS.json?env=prod&v=8"

    assert is_catalog_url(url)
    assert observed_catalog_version(url) == "v1"
    assert not is_catalog_url("https://cloudstorage.d2core.com/data/d4/affix_enUS.json")
    with pytest.raises(ValueError, match="versioned English"):
        observed_catalog_version("")
