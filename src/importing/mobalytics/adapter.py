import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from lxml.html import tostring

from src.importing.contracts import ImportRequest, ImportResult, ImportSourceError, VariantMetadata
from src.importing.conversion import as_string_keyed_mapping as _as_mapping
from src.importing.conversion import as_string_keyed_mapping_list as _as_mapping_list
from src.importing.conversion import as_text as _as_text
from src.importing.mobalytics.extraction import (
    _extract_mobalytics_season_number,
    _fix_input_url,
    _log_mobalytics_page_diagnostics,
)
from src.importing.mobalytics.filters import build_variant
from src.importing.pipeline import ExtractedBuild, save_build
from src.importing.web import load_page, retry_browser_importer, validated_url

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    import lxml.html
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonObject, JsonValue


LOGGER = logging.getLogger(__name__)
LOGGER.propagate = True
BUILD_GUIDE_BASE_URL = "https://mobalytics.gg/diablo-4/"
BUILD_SCRIPT_PREFIX = "window.__PRELOADED_STATE__="
PROFILE_GUIDE_BASE_URL = f"{BUILD_GUIDE_BASE_URL}profile"
SCRIPT_XPATH = "//script"
URL_HINT = "a mobalytics build guide"


class MobalyticsError(ImportSourceError):
    """Raised when Mobalytics page data cannot be extracted."""


@dataclass(frozen=True)
class _BuildState:
    data: JsonObject
    tags: list[JsonObject]
    variants: dict[str, JsonObject]
    variant_titles: dict[str, str]
    first_child_id: str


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
    first_child_id = ""
    for node in _iter_state_mappings(state):
        if "userGeneratedDocumentBySlug" in node:
            document = _as_mapping(node["userGeneratedDocumentBySlug"])
            data = _as_mapping(document.get("data"))
            if not build_data:
                build_data = _as_mapping(data.get("data"))
            tags.extend(_as_mapping_list(_as_mapping(data.get("tags")).get("data")))
        if "childrenVariants" in node:
            children = _as_mapping_list(node["childrenVariants"])
            if children and not first_child_id:
                first_child_id = _as_text(children[0].get("id"))
            for child in children:
                if (variant_id := _as_text(child.get("id"))) and (title := _as_text(child.get("title"))):
                    variant_titles.setdefault(variant_id, title)
    variants = {
        variant_id: variant
        for variant in _as_mapping_list(_as_mapping(build_data.get("buildVariants")).get("values"))
        if isinstance(variant_id := variant.get("id"), str)
    }
    return _BuildState(build_data, tags, variants, variant_titles, first_child_id)


def _load_build_page(url: str, driver: WebDriver) -> tuple[str, str, JsonValue | None, int]:
    """Load the preloaded state shared by variant discovery and import."""
    normalized_url = _fix_input_url(url=url)
    raw_html_data = load_page(driver, normalized_url, wait_xpaths=(SCRIPT_XPATH,))
    page_source = str(tostring(raw_html_data, encoding="unicode"))
    scripts = list(raw_html_data.iter("script"))
    state = _load_preloaded_state(scripts)
    return normalized_url, page_source, state, len(scripts)


@retry_browser_importer
def fetch_variants_mobalytics(request: ImportRequest, driver: WebDriver) -> list[VariantMetadata]:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return []
    url, _, state, _ = _load_build_page(url, driver)
    LOGGER.info("Loading %s for variants", url)
    build = _read_build_state(state)
    return [
        VariantMetadata(
            id=variant_id,
            name=build.variant_titles.get(variant_id) or _as_text(variant.get("name")) or f"Variant {variant_id}",
        )
        for variant_id, variant in build.variants.items()
    ]


@retry_browser_importer
def import_mobalytics(request: ImportRequest, driver: WebDriver) -> ImportResult | None:
    if (url := validated_url(request, BUILD_GUIDE_BASE_URL, hint=URL_HINT)) is None:
        return None
    if PROFILE_GUIDE_BASE_URL in url:
        LOGGER.error("Builds from user profiles are not supported at this time.")
        return None
    url, page_source, state, script_count = _load_build_page(url, driver)
    LOGGER.info("Loading %s", url)
    variant_id_from_url = None
    if "?variant=" in url:
        variant_id_from_url = url.split("?variant=")[1].split("&")[0]
    elif "activeVariantId," in url:
        variant_id_from_url = url.split("activeVariantId,")[1].split("&")[0]
    if state is None:
        _log_mobalytics_page_diagnostics(driver=driver, page_source=page_source, script_count=script_count)
        msg = "No script containing build data was found. This means Mobalytics has changed how they present data, please submit a bug."
        raise MobalyticsError(msg)

    build = _read_build_state(state)
    if not build.data:
        if "page you are looking for is archived" in page_source.casefold():
            LOGGER.warning("Mobalytics build is archived: %s", url)
            return None
        raise MobalyticsError(msg := "No build data found")
    build_header = _as_text(build.data.get("name"))
    class_name = next((_as_text(tag.get("name")).lower() for tag in build.tags if tag.get("groupSlug") == "class"), "")
    if not build_header:
        raise MobalyticsError(msg := "No build name found")
    if not class_name:
        raise MobalyticsError(msg := "No class name found")
    # URLs can retain an id for a variant that was deleted or made private.  In that
    # case import the first available variant rather than failing the whole build.
    variant_id = variant_id_from_url or build.first_child_id
    if variant_id not in build.variants:
        variant_id = next(iter(build.variants), "")
    selection = request.variant_selection
    variants_to_extract = []
    if request.options.multi_build:
        variants_to_extract = [vid for vid in build.variants if selection is None or vid in selection]
    elif variant_id:
        variants_to_extract = [variant_id]

    extracted_variants = []
    for vid in variants_to_extract:
        variant_data = build.variants[vid]
        slots = _as_mapping_list(_as_mapping(variant_data.get("genericBuilder")).get("slots"))
        if not slots:
            continue
        v_name = build.variant_titles.get(vid, "")

        variant = build_variant(
            items=slots,
            class_name=class_name,
            request=request,
            driver=driver,
            variant_name=v_name,
            build_name=f"{build_header} {v_name}".strip() if v_name else build_header,
            paragon_data=_as_mapping(variant_data.get("paragon")),
            error_type=MobalyticsError,
        )
        extracted_variants.append(variant)

    if not extracted_variants:
        raise MobalyticsError(msg := "No variants could be extracted")
    season_number = _extract_mobalytics_season_number(build.tags)
    return save_build(
        ExtractedBuild("mobalytics", class_name, build_header, season_number, extracted_variants), request, url
    )


def _load_preloaded_state(scripts: Iterable[lxml.html.HtmlElement]) -> JsonValue | None:
    for script in scripts:
        script_text = getattr(script, "text", None)
        if not isinstance(script_text, str) or not script_text.strip().startswith(BUILD_SCRIPT_PREFIX):
            continue
        try:
            return cast("JsonValue", json.loads(script_text.strip().replace(BUILD_SCRIPT_PREFIX, "")[:-1])) or None
        except json.JSONDecodeError as exc:
            message = "Mobalytics build data was not valid JSON"
            raise MobalyticsError(message) from exc
    return None
