from typing import TYPE_CHECKING

import pytest

from src.importing.d2core.catalog import AFFIX_SCHEMA, RECORDS_SCHEMA, by_key, fetch_catalog, load_catalog
from src.importing.d2core.errors import CATALOG_UNAVAILABLE, D2CoreImportError

if TYPE_CHECKING:
    from src.type_aliases import JsonValue


def test_catalog_is_fetched_for_the_observed_version(mocker) -> None:
    get = mocker.patch("src.importing.d2core.catalog.get_with_retry")
    get.return_value.json.return_value = [{"key": "a", "name": "First"}, {"key": "b", "name": "Second", "desc": None}]

    records = by_key(load_catalog(fetch_catalog, "v1", "aspect", RECORDS_SCHEMA))

    get.assert_called_once_with("https://cloudstorage.d2core.com/data/d4/v1/aspect_enUS.json?env=prod&v=8")
    assert {key: record.name for key, record in records.items()} == {"a": "First", "b": "Second"}


@pytest.mark.parametrize("payload", [{"not": "an affix catalog"}, {"affix": [{"name": "missing key"}]}])
def test_malformed_catalog_uses_stable_code(payload: JsonValue) -> None:
    with pytest.raises(D2CoreImportError) as error:
        load_catalog(lambda _url: payload, "v1", "affix", AFFIX_SCHEMA)

    assert error.value.code == CATALOG_UNAVAILABLE


def test_unreachable_catalog_uses_stable_code(mocker) -> None:
    mocker.patch("src.importing.d2core.catalog.get_with_retry", side_effect=ConnectionError)

    with pytest.raises(D2CoreImportError) as error:
        load_catalog(fetch_catalog, "v1", "affix", AFFIX_SCHEMA)

    assert str(error.value) == "D2C-E140: Unable to fetch the d2core affix catalog"
