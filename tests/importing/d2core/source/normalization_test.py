from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from src.importing import ImportOptions, ImportRequest, VariantSelection
from src.importing.d2core import D2CoreImportSource
from src.importing.d2core.browser import BrowserSnapshot
from src.importing.d2core.catalog import CatalogStore
from src.importing.d2core.errors import NO_USABLE_VARIANT, SCHEMA_DRIFT, D2CoreImportError
from src.importing.d2core.source.normalization import (
    class_name,
    decode_body,
    normalize_build,
    resolve_variants,
    select_variant_name,
)
from src.importing.filters import PLAYER_CLASSES

from .core_test import _snapshot, _snapshot_build

if TYPE_CHECKING:
    from src.type_aliases import JsonValue


@pytest.mark.parametrize("source_class", [*PLAYER_CLASSES, "unfamiliar class"])
def test_public_import_metadata_covers_known_and_unknown_classes(mocker, source_class: str) -> None:
    snapshot, catalog = _snapshot()
    build = cast("dict[str, JsonValue]", _snapshot_build(snapshot)["data"])
    build["char"] = source_class
    store = mocker.Mock()
    store.save_new.side_effect = lambda *, file_name, **_: SimpleNamespace(file_name=file_name)
    mocker.patch("src.profiles.ProfileDocumentStore.default", return_value=store)
    result = D2CoreImportSource(
        snapshot=BrowserSnapshot(build, snapshot.catalog_url), catalog_fetcher=catalog
    ).import_build(ImportRequest("https://d2core.com/d4/planner?bd=offline"))
    expected = "unknown" if source_class == "unfamiliar class" else source_class
    assert result.saved_file_name is not None
    assert expected in result.saved_file_name


def test_source_helpers_provide_stable_variant_labels_and_schema_errors() -> None:
    assert select_variant_name({"name": ""}, 3) == "Variant 3"
    assert select_variant_name({}, 3) == "Variant 3"
    with pytest.raises(D2CoreImportError) as error:
        decode_body("not-json")
    assert error.value.code == SCHEMA_DRIFT


def test_unknown_class_metadata_does_not_log_source_text(caplog) -> None:
    caplog.set_level("ERROR")

    assert class_name("private owner description") == "Unknown"
    assert not caplog.records


def test_multi_variant_resolution_preserves_source_order_and_warns_unknown_ids() -> None:
    variants = [{"name": "first"}, {"name": "second"}, {"name": "third"}]
    warnings: list[tuple[str, str, str, str]] = []
    request = ImportRequest(
        "https://d2core.com/d4/planner?bd=offline",
        options=ImportOptions(multi_build=True),
        variant_selection=VariantSelection(("3", "1", "3", "9")),
    )

    def warn(code: str, variant: str, module: str, key: str) -> None:
        warnings.append((code, variant, module, key))

    selected = resolve_variants(variants, None, request, warn)

    assert [index for index, _ in selected] == [1, 3]
    assert warnings == [("D2C-W101", "", "selection", "9")]


def test_normalize_build_rejects_empty_selection() -> None:
    catalogs = CatalogStore(version="test", data={"affix": {}})

    with pytest.raises(D2CoreImportError) as error:
        normalize_build(
            {},
            [],
            ImportRequest("https://d2core.com/d4/planner?bd=offline"),
            catalogs,
            source_name="d2core",
            ensure_open=lambda: None,
            warn=lambda *_: None,
            set_variant=lambda _: None,
        )

    assert error.value.code == NO_USABLE_VARIANT
