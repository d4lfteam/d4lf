import logging
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Annotated

from pydantic import BeforeValidator, TypeAdapter

from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata
from src.importing.d2core.browser import BrowserSnapshot, acquire_snapshot
from src.importing.d2core.catalog import (
    AFFIX_SCHEMA,
    RECORDS_SCHEMA,
    TALISMAN_SCHEMA,
    ParagonCatalog,
    by_key,
    fetch_catalog,
    load_catalog,
)
from src.importing.d2core.equipment import normalize_equipment
from src.importing.d2core.errors import (
    NO_USABLE_VARIANT,
    OPTIONAL_CATALOG,
    OPTIONAL_NO_OUTPUT,
    SCHEMA_DRIFT,
    UNUSABLE_VARIANT,
    D2CoreImportError,
)
from src.importing.d2core.paragon import normalize_paragon
from src.importing.d2core.talisman import enabled_talismans, normalize_talismans
from src.importing.d2core.url import D2CoreUrl, parse_d2core_url
from src.importing.filters import get_class_name
from src.importing.pipeline import ExtractedBuild, Variant, save_build

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from src.importing.contracts import ImportOptions
    from src.importing.d2core.planner import PlannerVariant
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)


class D2CoreImportSource:
    name = "d2core"

    def __init__(
        self, *, catalog_fetcher: Callable[[str], JsonValue] = fetch_catalog, snapshot: BrowserSnapshot | None = None
    ) -> None:
        self._fetch_catalog = catalog_fetcher
        self._snapshot = snapshot
        self._closed = False
        self._warnings: set[tuple[int, str, str, str]] = set()

    # Closing the importer window must stop a running import from saving a profile.
    def close(self) -> None:
        self._closed = True

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        with _logged_errors():
            build = self._load(parse_d2core_url(request.url)).build
        return [VariantMetadata(id=str(variant.position), name=variant.name) for variant in build.variants]

    def import_build(self, request: ImportRequest) -> ImportResult:
        with _logged_errors():
            planner = parse_d2core_url(request.url)
            snapshot = self._load(planner)
            build = snapshot.build
            class_name = get_class_name(build.class_name or "")
            selected = _select_variants(build.variants, planner, request)
            variants = self._normalize(selected, class_name, snapshot.catalog_version, request.options)
            if not variants:
                raise D2CoreImportError(NO_USABLE_VARIANT, "None of the selected d2core Variants had usable equipment")
            self._require_open()
            extracted = ExtractedBuild(self.name, class_name, build.title, build.season, variants)
            result = save_build(extracted, replace(request, url=planner.canonical), planner.canonical)
        LOGGER.info(
            "d2core import complete: created_profiles=%d warnings=%d", len(result.saved_file_names), len(self._warnings)
        )
        return result

    def _load(self, planner: D2CoreUrl) -> BrowserSnapshot:
        self._require_open()
        if self._snapshot is None:
            self._snapshot = acquire_snapshot(planner)
            self._require_open()
        return self._snapshot

    def _require_open(self) -> None:
        if self._closed:
            raise D2CoreImportError(SCHEMA_DRIFT, "The d2core import session is closed")

    def _normalize(
        self, selected: list[PlannerVariant], class_name: str, version: str, options: ImportOptions
    ) -> list[Variant]:
        def load[T](kind: str, schema: TypeAdapter[T]) -> T:
            return load_catalog(self._fetch_catalog, version, kind, schema)

        def load_optional[T](
            kind: str, schema: TypeAdapter[T], is_needed: Callable[[PlannerVariant], bool]
        ) -> T | None:
            if not (affected := [planned for planned in selected if is_needed(planned)]):
                return None
            try:
                return load(kind, schema)
            except D2CoreImportError:
                for planned in affected:
                    self._warn(planned, OPTIONAL_CATALOG, kind)
                return None

        affixes = by_key(load("affix", AFFIX_SCHEMA).affix)
        has_uniques = any(item.type == "uniqueItem" for planned in selected for item in planned.gear.values())
        uniques = by_key(load("uniqueItem", RECORDS_SCHEMA)) if has_uniques else {}
        aspect_records = load_optional(
            "aspect", RECORDS_SCHEMA, lambda planned: options.import_aspect_upgrades and _has_base_aspect(planned)
        )
        aspects = by_key(aspect_records) if aspect_records is not None else None
        talismans = load_optional(
            "talisman", TALISMAN_SCHEMA, lambda planned: bool(enabled_talismans(planned, options))
        )
        paragon = load_optional(
            "paragon", _paragon_schema(class_name), lambda planned: options.export_paragon and bool(planned.paragon)
        )

        variants = []
        for planned in selected:
            warn = partial(self._warn, planned)
            variant = normalize_equipment(
                planned,
                class_name=class_name,
                affixes=affixes,
                uniques=uniques,
                aspects=aspects,
                options=options,
                warn=warn,
            )
            if aspects is not None and _has_base_aspect(planned) and not variant.aspect_upgrade_filters:
                warn(OPTIONAL_NO_OUTPUT, "aspect")
            if talismans is not None:
                variant.charm_filters, variant.seal_filters = normalize_talismans(planned, talismans, options, warn)
                filters = {"charm": variant.charm_filters, "seal": variant.seal_filters}
                for category in sorted(enabled_talismans(planned, options)):
                    if not filters[category]:
                        warn(OPTIONAL_NO_OUTPUT, category)
            if paragon is not None:
                variant.paragon_steps = normalize_paragon(planned, class_name=class_name, catalog=paragon, warn=warn)
                if not variant.paragon_steps:
                    warn(OPTIONAL_NO_OUTPUT, "paragon")
            if variant.affix_filters:
                variants.append(variant)
            else:
                warn(UNUSABLE_VARIANT, "equipment")
        return variants

    def _warn(self, planned: PlannerVariant, code: str, module: str, key: str = "") -> None:
        # Variants can share a name, so their position identifies them.
        marker = (planned.position, code, module, key)
        if marker not in self._warnings:
            self._warnings.add(marker)
            context = " ".join(value for value in (planned.name, module, key) if value)
            LOGGER.warning("%s d2core import degraded (%s)", code, context)


@contextmanager
def _logged_errors() -> Generator[None]:
    try:
        yield
    except D2CoreImportError as error:
        LOGGER.error("%s %s", error.code, error.detail)
        raise


def _select_variants(
    variants: list[PlannerVariant], planner: D2CoreUrl, request: ImportRequest
) -> list[PlannerVariant]:
    if request.options.multi_build:
        selection = request.variant_selection
        return [variant for variant in variants if selection is None or str(variant.position) in selection]
    index = planner.variant - 1 if 1 <= planner.variant <= len(variants) else 0
    return variants[index : index + 1]


def _has_base_aspect(planned: PlannerVariant) -> bool:
    return any(item.has_base_aspect for item in planned.gear.values())


# The file also holds shared sections with other shapes, so only the class being imported is validated.
def _paragon_schema(class_name: str) -> TypeAdapter[ParagonCatalog]:
    missing_class: JsonObject = {"board": {}, "glyph": {}}

    def select_class(catalog: JsonObject) -> JsonValue:
        return catalog.get(class_name, missing_class)

    return TypeAdapter(Annotated[ParagonCatalog, BeforeValidator(select_class)])
