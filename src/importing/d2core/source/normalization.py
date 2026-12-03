from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, cast

from src.importing.d2core.equipment import normalize_variant
from src.importing.d2core.errors import (
    NO_USABLE_VARIANT,
    OPTIONAL_CATALOG,
    OPTIONAL_NO_OUTPUT,
    UNKNOWN_SELECTION,
    UNUSABLE_VARIANT,
    D2CoreCatalogError,
    D2CoreImportError,
)
from src.importing.d2core.optional import has_talisman_category, normalize_talismans
from src.importing.d2core.paragon import normalize_paragon
from src.importing.filters import PLAYER_CLASSES
from src.importing.pipeline import ExtractedBuild

if TYPE_CHECKING:
    from src.importing.contracts import ImportRequest
    from src.importing.d2core.catalog import CatalogStore
    from src.type_aliases import JsonValue

Warn = Callable[[str, str, str, str], None]
type Selected = list[tuple[int, Mapping[str, JsonValue]]]


def normalize_build(
    raw_build: Mapping[str, JsonValue],
    selected: Selected,
    request: ImportRequest,
    catalogs: CatalogStore,
    *,
    source_name: str,
    ensure_open: Callable[[], None],
    warn: Warn,
    set_variant: Callable[[str], None],
) -> ExtractedBuild:
    ensure_open()
    catalogs.load("affix")
    if has_type(selected, "uniqueitem"):
        catalogs.load("uniqueItem")
    ensure_open()
    aspect_selected = [item for item in selected if _has_base_aspect_attempt(item[1])]
    talisman_selected = [
        item
        for item in selected
        if (request.options.import_charms and has_talisman_category(item[1], "charm"))
        or (request.options.import_seals and has_talisman_category(item[1], "seal"))
    ]
    paragon_selected = [item for item in selected if bool(item[1].get("paragon"))]
    aspect_enabled = load_optional_catalog(
        catalogs, "aspect", bool(aspect_selected) and request.options.import_aspect_upgrades, aspect_selected, warn
    )
    talisman_enabled = load_optional_catalog(catalogs, "talisman", bool(talisman_selected), talisman_selected, warn)
    paragon_enabled = load_optional_catalog(
        catalogs, "paragon", bool(paragon_selected) and request.options.export_paragon, paragon_selected, warn
    )
    normalized_class_name = class_name(raw_build.get("char"))
    normalized = []
    for index, raw_variant in selected:
        ensure_open()
        set_variant(str(index))
        name = select_variant_name(raw_variant, index)
        variant = normalize_variant(
            raw_variant,
            variant_name=name,
            class_name=normalized_class_name,
            catalogs=catalogs,
            import_greater_affixes=request.options.import_greater_affixes,
            require_greater_affixes=request.options.require_greater_affixes,
            import_aspect_upgrades=aspect_enabled,
            warn=warn,
        )
        if aspect_enabled and _has_base_aspect_attempt(raw_variant) and not variant.aspect_upgrade_filters:
            warn(OPTIONAL_NO_OUTPUT, name, "aspect", "")
        if talisman_enabled:
            charm_filters, seal_filters = normalize_talismans(
                raw_variant,
                variant_name=name,
                catalogs=catalogs,
                import_greater_affixes=request.options.import_greater_affixes,
                require_greater_affixes=request.options.require_greater_affixes,
                import_charms=request.options.import_charms,
                import_seals=request.options.import_seals,
                warn=warn,
            )
            variant.charm_filters = charm_filters
            variant.seal_filters = seal_filters
            if request.options.import_charms and has_talisman_category(raw_variant, "charm") and not charm_filters:
                warn(OPTIONAL_NO_OUTPUT, name, "charm", "")
            if request.options.import_seals and has_talisman_category(raw_variant, "seal") and not seal_filters:
                warn(OPTIONAL_NO_OUTPUT, name, "seal", "")
        if paragon_enabled:
            paragon_steps = normalize_paragon(
                raw_variant, class_name=normalized_class_name, variant_name=name, catalogs=catalogs, warn=warn
            )
            if not paragon_steps:
                warn(OPTIONAL_NO_OUTPUT, name, "paragon", "")
            else:
                variant.paragon_steps = paragon_steps
        if not variant.affix_filters:
            warn(UNUSABLE_VARIANT, name, "equipment", "")
            continue
        normalized.append(variant)
    if not normalized:
        raise D2CoreImportError(NO_USABLE_VARIANT, "None of the selected d2core Variants had usable equipment")
    return ExtractedBuild(
        source_name=source_name,
        class_name=normalized_class_name,
        build_header=str(raw_build.get("title", "") or ""),
        season_number=str(raw_build.get("season", "") or ""),
        variants=normalized,
    )


def _has_base_aspect_attempt(raw_variant: Mapping[str, JsonValue]) -> bool:
    return any(
        isinstance(item, Mapping)
        and str(item.get("type", "")).casefold() == "legendary"
        and bool(item.get("key"))
        and not any(item.get(field) for field in ("transfiguredAspect", "transfiguredAspectName"))
        for item in cast("Mapping[str, JsonValue]", raw_variant.get("gear", {})).values()
    )


def select_variant_name(value: Mapping[str, JsonValue], index: int) -> str:
    return str(value.get("name", "")).strip() or f"Variant {index}"


def class_name(value: JsonValue) -> str:
    lowered = str(value).casefold()
    return next((known.title() for known in PLAYER_CLASSES if known in lowered), "Unknown")


def has_type(selected: Selected, item_type: str) -> bool:
    return any(
        isinstance(item, Mapping) and str(item.get("type", "")).casefold() == item_type
        for _, variant in selected
        for item in cast("Mapping[str, JsonValue]", variant.get("gear", {})).values()
    )


def resolve_variants(
    variants: Sequence[Mapping[str, JsonValue]], planner_variant: int | None, request: ImportRequest, warn: Warn
) -> Selected:
    available = list(enumerate(variants, start=1))
    if request.options.multi_build and request.variant_selection is not None:
        wanted = set(request.variant_selection.ids)
        for value in wanted - {str(index) for index, _ in available}:
            warn(UNKNOWN_SELECTION, "", "selection", value)
        selected = [(index, value) for index, value in available if str(index) in wanted]
    elif request.options.multi_build:
        selected = available
    else:
        selected_index = planner_variant if planner_variant in {index for index, _ in available} else 1
        selected = [(index, value) for index, value in available if index == selected_index]
    if not selected:
        raise D2CoreImportError(NO_USABLE_VARIANT, "No selected d2core Variant could be resolved")
    return selected


def load_optional_catalog(catalogs: CatalogStore, kind: str, enabled: bool, selected: Selected, warn: Warn) -> bool:
    if not enabled:
        return False
    try:
        catalogs.load(kind)
    except D2CoreCatalogError:
        for index, raw_variant in selected:
            warn(OPTIONAL_CATALOG, f"{index}:{select_variant_name(raw_variant, index)}", kind, "")
        return False
    return True
