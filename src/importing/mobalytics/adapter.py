import json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast
from urllib.parse import unquote

from lxml.html import tostring

from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata
from src.importing.conversion import as_string_keyed_mapping as _as_mapping
from src.importing.conversion import as_string_keyed_mapping_list as _as_mapping_list
from src.importing.conversion import as_text as _as_text
from src.importing.mobalytics.extraction import (
    MobalyticsError,
    _extract_mobalytics_season_number,
    _log_mobalytics_page_diagnostics,
)
from src.importing.mobalytics.filters import build_variant
from src.importing.mobalytics.paragon import extract_mobalytics_paragon_steps
from src.importing.pipeline import ExtractedBuild, save_build
from src.importing.web import load_page, retry_eager_browser_importer, validated_url

if TYPE_CHECKING:
    from collections.abc import Iterator

    from lxml.html import HtmlElement
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonObject, JsonValue


LOGGER = logging.getLogger(__name__)
BUILD_GUIDE_BASE_URL = "https://mobalytics.gg/diablo-4/"
BUILD_SCRIPT_PREFIX = "window.__PRELOADED_STATE__="
PROFILE_GUIDE_BASE_URL = f"{BUILD_GUIDE_BASE_URL}profile"
SCRIPT_XPATH = "//script"
URL_HINT = "a mobalytics build guide"


@dataclass(frozen=True)
class _BuildState:
    data: JsonObject
    tags: list[JsonObject]
    variants: dict[str, JsonObject]
    variant_titles: dict[str, str]


def _iter_state_mappings(value: JsonValue) -> Iterator[Mapping[str, JsonValue]]:
    if isinstance(value, Mapping):
        mapping = cast("Mapping[str, JsonValue]", value)
        yield mapping
        for child in mapping.values():
            yield from _iter_state_mappings(child)
    elif isinstance(value, Sequence) and not isinstance(value, str):
        for child in value:
            yield from _iter_state_mappings(child)


def _read_build_state(state: JsonValue) -> _BuildState:
    build_data: JsonObject = {}
    tags: list[JsonObject] = []
    variant_titles: dict[str, str] = {}
    for node in _iter_state_mappings(state):
        if "userGeneratedDocumentBySlug" in node:
            document = _as_mapping(node["userGeneratedDocumentBySlug"])
            data = _as_mapping(document.get("data"))
            if not build_data:
                build_data = _as_mapping(data.get("data"))
            tags.extend(_as_mapping_list(_as_mapping(data.get("tags")).get("data")))
        if "childrenVariants" in node:
            for child in _as_mapping_list(node["childrenVariants"]):
                if variant_id := _as_text(child.get("id")):
                    variant_titles[variant_id] = variant_titles.get(variant_id) or _as_text(child.get("title"))
    variants = {
        variant_id: variant
        for variant in _as_mapping_list(_as_mapping(build_data.get("buildVariants")).get("values"))
        if (variant_id := _as_text(variant.get("id")))
    }
    return _BuildState(build_data, tags, variants, variant_titles)


def _load_build_page(url: str, driver: WebDriver) -> tuple[str, HtmlElement, JsonValue]:
    normalized_url = unquote(url)
    page = load_page(driver, normalized_url, wait_xpaths=(SCRIPT_XPATH,))
    for script in page.iter("script"):
        if (text := (script.text or "").strip()).startswith(BUILD_SCRIPT_PREFIX):
            return normalized_url, page, cast("JsonValue", json.loads(text.removeprefix(BUILD_SCRIPT_PREFIX)[:-1]))
    return normalized_url, page, None


@retry_eager_browser_importer
def fetch_variants_mobalytics(request: ImportRequest, driver: WebDriver) -> list[VariantMetadata]:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return []
    url, _, state = _load_build_page(url, driver)
    LOGGER.info("Loading %s for variants", url)
    build = _read_build_state(state)
    return [
        VariantMetadata(
            id=variant_id,
            name=build.variant_titles.get(variant_id) or _as_text(variant.get("name")) or f"Variant {variant_id}",
        )
        for variant_id, variant in build.variants.items()
    ]


@retry_eager_browser_importer
def import_mobalytics(request: ImportRequest, driver: WebDriver) -> ImportResult | None:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return None
    if PROFILE_GUIDE_BASE_URL in url:
        LOGGER.error("Builds from user profiles are not supported at this time.")
        return None
    url, page, state = _load_build_page(url, driver)
    LOGGER.info("Loading %s", url)
    variant_match = re.search(r"activeVariantId,([^&#]+)", url)
    if state is None:
        _log_mobalytics_page_diagnostics(driver, page)
        msg = "No script containing build data was found. This means Mobalytics has changed how they present data, please submit a bug."
        raise MobalyticsError(msg)

    build = _read_build_state(state)
    if not build.data:
        if "page you are looking for is archived" in str(tostring(page, encoding="unicode")).casefold():
            LOGGER.warning("Mobalytics build is archived: %s", url)
            return None
        raise MobalyticsError(msg := "No build data found")
    build_header = _as_text(build.data.get("name"))
    class_name = next((_as_text(tag.get("name")).lower() for tag in build.tags if tag.get("groupSlug") == "class"), "")
    if not build_header:
        raise MobalyticsError(msg := "No build name found")
    if not class_name:
        raise MobalyticsError(msg := "No class name found")
    # URLs can keep the id of a deleted or private variant; fall back to the first variant.
    variant_id = variant_match[1] if variant_match else next(iter(build.variant_titles), "")
    if variant_id not in build.variants:
        variant_id = next(iter(build.variants), "")
    variants_to_extract = [variant_id] if variant_id else []
    if request.options.multi_build:
        selection = request.variant_selection
        variants_to_extract = [vid for vid in build.variants if selection is None or vid in selection]

    extracted_variants = []
    for vid in variants_to_extract:
        variant_data = build.variants[vid]
        slots = _as_mapping_list(_as_mapping(variant_data.get("genericBuilder")).get("slots"))
        if not slots:
            continue
        variant = build_variant(slots, class_name, request.options, driver)
        variant.name = build.variant_titles.get(vid, "")
        variant.paragon_steps = extract_mobalytics_paragon_steps(_as_mapping(variant_data.get("paragon")))
        variant.paragon_build_name = f"{build_header} {variant.name}".strip()
        extracted_variants.append(variant)

    if not extracted_variants:
        raise MobalyticsError(msg := "No variants could be extracted")
    season_number = _extract_mobalytics_season_number(build.tags)
    return save_build(
        ExtractedBuild("mobalytics", class_name, build_header, season_number, extracted_variants), request, url
    )
