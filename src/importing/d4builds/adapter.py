import logging
import re
from typing import TYPE_CHECKING

from lxml import etree

from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata
from src.importing.d4builds.constants import BASE_URL, BUILD_OVERVIEW_XPATH, PAPERDOLL_XPATH
from src.importing.d4builds.metadata import BuildPage, D4BuildsError, read_build_page
from src.importing.d4builds.variants import extract_variant
from src.importing.pipeline import ExtractedBuild, save_build
from src.importing.web import load_page, retry_browser_importer, validated_url

if TYPE_CHECKING:
    from collections.abc import Iterator

    from selenium.webdriver.remote.webdriver import WebDriver


LOGGER = logging.getLogger(__name__)
MAX_VARIANTS = 50


def _load_variant_page(url: str, driver: WebDriver, *, wait_for_paperdoll: bool = False) -> BuildPage:
    if wait_for_paperdoll:
        data = load_page(driver, url, wait_xpaths=(BUILD_OVERVIEW_XPATH, PAPERDOLL_XPATH), settle_seconds=5)
    else:
        data = load_page(driver, url, wait_xpaths=(BUILD_OVERVIEW_XPATH,))
    return read_build_page(data)


def _variant_url(url: str, variant_index: int) -> str:
    if "var=" in url:
        return re.sub(r"var=\d+", f"var={variant_index}", url)
    return f"{url}{'&' if '?' in url else '?'}var={variant_index}"


def _iter_variant_pages(
    url: str, driver: WebDriver, *, selection: tuple[str, ...] | None = None, wait_for_paperdoll: bool = False
) -> Iterator[tuple[int, BuildPage]]:
    seen_variant_keys: set[str] = set()
    for variant_index in range(MAX_VARIANTS):
        if selection is not None and str(variant_index) not in selection:
            continue
        url_variant = _variant_url(url, variant_index)
        LOGGER.info("Loading %s", url_variant)
        loaded_page = _load_variant_page(url_variant, driver, wait_for_paperdoll=wait_for_paperdoll)
        if selection is None:
            variant_key = loaded_page.variant_name or etree.tostring(loaded_page.data, encoding="unicode")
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
        variants.append(VariantMetadata(id=str(var_index), name=loaded_page.variant_name or f"Variant {var_index + 1}"))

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
        pages = [(0, _load_variant_page(url, driver, wait_for_paperdoll=True))]

    for _var_index, final_page in pages:
        variants.append(extract_variant(final_page, driver, request))

    if request.options.multi_build and len(variants) == MAX_VARIANTS:
        LOGGER.warning("Stopped D4Builds import after %s variants", MAX_VARIANTS)

    if final_page is None:
        message = "No variants could be extracted"
        raise D4BuildsError(message)
    build = ExtractedBuild(
        "d4builds", final_page.class_name, final_page.build_header, final_page.season_number, variants
    )
    return save_build(build, request, url)
