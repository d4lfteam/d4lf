"""Session-owned public d2core import source."""

import copy
import logging
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from threading import Lock
from typing import TYPE_CHECKING, cast

from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata
from src.importing.d2core.browser import BrowserSnapshot, acquire_snapshot
from src.importing.d2core.catalog import CatalogStore, fetch_catalog, observed_catalog_version
from src.importing.d2core.envelope import decode_build_envelope
from src.importing.d2core.errors import SCHEMA_DRIFT, D2CoreImportError
from src.importing.d2core.source.normalization import (
    decode_body,
    normalize_build,
    resolve_variants,
    select_variant_name,
)
from src.importing.d2core.url import D2CoreUrl, parse_d2core_url
from src.importing.pipeline import save_build

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)


class D2CoreImportSource:
    """Acquire one public planner snapshot and use it for all later operations.

    One lock guards the session state because the importer window may close the session while a worker
    thread still runs; every stage re-checks that the session is open before continuing.
    """

    name = "d2core"

    def __init__(
        self, *, catalog_fetcher: Callable[[str], JsonValue] = fetch_catalog, snapshot: BrowserSnapshot | None = None
    ) -> None:
        self._fetch_catalog = catalog_fetcher
        self._snapshot = (
            None if snapshot is None else replace(snapshot, response_body=copy.deepcopy(snapshot.response_body))
        )
        self._build: JsonObject | None = None
        self._catalogs: CatalogStore | None = None
        self._planner: D2CoreUrl | None = None
        self._closed = False
        self._lock = Lock()
        self._warnings: set[tuple[str, str, str, str]] = set()
        self._warning_variant = ""

    @property
    def closed(self) -> bool:
        return self._closed

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        with self._closing_on_error():
            _, build, _ = self._load(request)
            result = [
                VariantMetadata(id=str(index), name=select_variant_name(value, index))
                for index, value in enumerate(cast("list[JsonValue]", build.get("variants", [])), start=1)
                if isinstance(value, Mapping)
            ]
            self._ensure_open()
        return result

    def import_build(self, request: ImportRequest) -> ImportResult:
        with self._closing_on_error():
            planner, build, version = self._load(request)
            canonical_request = replace(request, url=planner.canonical)
            selected = resolve_variants(build.get("variants", []), planner.variant, request, self._warn)
            normalized = normalize_build(
                build,
                selected,
                canonical_request,
                self._catalog_store(version),
                source_name=self.name,
                ensure_open=self._ensure_open,
                warn=self._warn,
                set_variant=self._set_warning_variant,
            )
            self._ensure_open()
            result = save_build(normalized, canonical_request, planner.canonical)
        LOGGER.info(
            "d2core import complete: created_profiles=%d warnings=%d", len(result.saved_file_names), len(self._warnings)
        )
        self.close()
        return result

    @contextmanager
    def _closing_on_error(self) -> Generator[None]:
        """Log terminal d2core errors and close the session when an operation fails."""
        try:
            yield
        except BaseException as error:
            if isinstance(error, D2CoreImportError):
                LOGGER.error("%s %s", error.code, error.detail)
            self.close()
            raise

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._catalogs is not None:
                self._catalogs.clear()
            self._catalogs = None
            self._snapshot = None
            self._build = None
            self._planner = None
            self._warnings.clear()
            self._warning_variant = ""

    def _ensure_open(self) -> None:
        with self._lock:
            self._raise_if_closed()

    def _raise_if_closed(self) -> None:
        if self._closed:
            raise D2CoreImportError(SCHEMA_DRIFT, "The d2core import session is closed")

    def _load(self, request: ImportRequest) -> tuple[D2CoreUrl, JsonObject, str]:
        """Acquire and decode the planner snapshot once, returning its build and catalog version."""
        with self._lock:
            self._raise_if_closed()
            planner = parse_d2core_url(request.url)
            if self._planner is not None and self._planner.canonical != planner.canonical:
                raise D2CoreImportError(SCHEMA_DRIFT, "A d2core session cannot change planner URLs")
            self._planner = planner
            snapshot, build = self._snapshot, self._build
        snapshot = snapshot or acquire_snapshot(planner)
        with self._lock:
            self._raise_if_closed()
            self._snapshot = snapshot
        if build is None:
            build = decode_build_envelope(decode_body(snapshot.response_body), planner.build_id)
        try:
            version = observed_catalog_version(snapshot.catalog_url)
        except ValueError as error:
            raise D2CoreImportError(SCHEMA_DRIFT, "The d2core catalog URL was invalid") from error
        with self._lock:
            self._raise_if_closed()
            self._build = build
        return planner, build, version

    def _catalog_store(self, version: str) -> CatalogStore:
        with self._lock:
            self._raise_if_closed()
            if self._catalogs is None:
                self._catalogs = CatalogStore(version=version, fetch=self._fetch_catalog)
            return self._catalogs

    def _set_warning_variant(self, variant: str) -> None:
        self._warning_variant = variant

    def _warn(self, code: str, variant: str, module: str, key: str) -> None:
        """Log one recoverable degradation per code/current Variant/module/stable-key tuple."""
        marker = (code, self._warning_variant or variant, module, key)
        if marker in self._warnings:
            return
        self._warnings.add(marker)
        context = " ".join(value for value in (variant, module, key) if value)
        LOGGER.warning("%s d2core import degraded%s", code, f" ({context})" if context else "")
