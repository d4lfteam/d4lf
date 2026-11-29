import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lxml import etree

from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata, VariantSelection
from src.importing.d4builds.constants import BASE_URL, BUILD_OVERVIEW_XPATH, PAPERDOLL_XPATH
from src.importing.d4builds.metadata import D4BuildsError, _extract_build_metadata
from src.importing.d4builds.variants import extract_variant
from src.importing.pipeline import ExtractedBuild, save_build
from src.importing.web import load_page, retry_browser_importer, validated_url

if TYPE_CHECKING:
    from collections.abc import Iterator

    from selenium.webdriver.remote.webdriver import WebDriver


LOGGER = logging.getLogger(__name__)
MAX_VARIANTS = 50


@dataclass(frozen=True, slots=True)
class _LoadedVariantPage:
    data: etree._Element
    class_name: str
    build_header: str
    season_number: str
    variant_name: str


def _load_variant_page(url: str, driver: WebDriver, *, wait_for_paperdoll: bool = False) -> _LoadedVariantPage:
    if wait_for_paperdoll:
        data = load_page(driver, url, wait_xpaths=(BUILD_OVERVIEW_XPATH, PAPERDOLL_XPATH), settle_seconds=5)
    else:
        data = load_page(driver, url, wait_xpaths=(BUILD_OVERVIEW_XPATH,))
    class_name, build_header, season_number, variant_name = _extract_build_metadata(data=data)
    return _LoadedVariantPage(data, class_name, build_header, season_number, variant_name)


def _variant_url(url: str, variant_index: int) -> str:
    url_variant = url if "?" not in url else re.sub(r"var=\d+", f"var={variant_index}", url)
    if "var=" not in url_variant:
        url_variant += f"&var={variant_index}" if "?" in url_variant else f"?var={variant_index}"
    return url_variant


def _variant_key(loaded_page: _LoadedVariantPage) -> str:
    if loaded_page.variant_name:
        return loaded_page.variant_name
    return etree.tostring(loaded_page.data, encoding="unicode")


def _iter_variant_pages(
    url: str, driver: WebDriver, *, selection: VariantSelection | None = None, wait_for_paperdoll: bool = False
) -> Iterator[tuple[int, _LoadedVariantPage]]:
    seen_variant_keys: set[str] = set()
    for variant_index in range(MAX_VARIANTS):
        if selection is not None and str(variant_index) not in selection:
            continue
        url_variant = _variant_url(url, variant_index)
        LOGGER.info("Loading %s", url_variant)
        loaded_page = _load_variant_page(url_variant, driver, wait_for_paperdoll=wait_for_paperdoll)
        if selection is None:
            variant_key = _variant_key(loaded_page)
            if variant_key in seen_variant_keys:
                break
            seen_variant_keys.add(variant_key)
        yield variant_index, loaded_page


@retry_browser_importer
def fetch_variants_d4builds(request: ImportRequest, driver: WebDriver) -> list[VariantMetadata]:
    if (url := validated_url(request, BASE_URL, hint="a d4builds url")) is None:
        return []

    variants = []
    for var_index, loaded_page in _iter_variant_pages(url, driver, selection=request.variant_selection):
        variant_name = loaded_page.variant_name
        variants.append(VariantMetadata(id=str(var_index), name=variant_name or f"Variant {var_index + 1}"))

    if len(variants) == MAX_VARIANTS:
        LOGGER.warning("Stopped D4Builds variant discovery after %s variants", MAX_VARIANTS)

    return variants


@retry_browser_importer
def import_d4builds(request: ImportRequest, driver: WebDriver) -> ImportResult | None:
    if (url := validated_url(request, BASE_URL, hint="a d4builds url")) is None:
        return None
    variants = []
    final_page = None
    if request.options.multi_build:
        pages = _iter_variant_pages(url, driver, selection=request.variant_selection, wait_for_paperdoll=True)
    else:
        pages = iter(((0, _load_variant_page(url, driver, wait_for_paperdoll=True)),))

    for _var_index, final_page in pages:
        if not final_page.data.xpath(BUILD_OVERVIEW_XPATH):
            message = "No items found"
            LOGGER.error(message)
            if not request.options.multi_build:
                raise D4BuildsError(message)
            continue
        variants.append(
            extract_variant(
                data=final_page.data,
                driver=driver,
                request=request,
                class_name=final_page.class_name,
                build_header=final_page.build_header,
                variant_name=final_page.variant_name,
            )
        )

        if not request.options.multi_build:
            break

    if request.options.multi_build and len(variants) == MAX_VARIANTS:
        LOGGER.warning("Stopped D4Builds import after %s variants", MAX_VARIANTS)

    if not variants or final_page is None:
        message = "No variants could be extracted"
        raise D4BuildsError(message)
    build = ExtractedBuild(
        "d4builds", final_page.class_name, final_page.build_header, final_page.season_number, variants
    )
    return save_build(build, request, url)
