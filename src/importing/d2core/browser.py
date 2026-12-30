import logging
import re
import time
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.options import PageLoadStrategy

from src.importing.d2core.errors import BROWSER_CAPABILITY, INITIALIZATION_TIMEOUT, D2CoreImportError
from src.importing.d2core.planner import decode_build
from src.importing.web import setup_webdriver

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.d2core.planner import PlannerBuild
    from src.importing.d2core.url import D2CoreUrl

LOGGER = logging.getLogger(__name__)
ATTEMPT_TIMEOUT = 30.0
CATALOG_URL_REGEX = re.compile(r"https://cloudstorage\.d2core\.com/data/d4/([^/]+)/\w+_enUS\.json")


@dataclass(frozen=True, slots=True)
class BrowserSnapshot:
    build: PlannerBuild
    catalog_version: str


def acquire_snapshot(planner: D2CoreUrl) -> BrowserSnapshot:
    try:
        return _acquire_once(planner)
    except D2CoreImportError as error:
        if error.code != INITIALIZATION_TIMEOUT:
            raise
        return _acquire_once(planner)


def _acquire_once(planner: D2CoreUrl) -> BrowserSnapshot:
    try:
        driver = setup_webdriver(page_load_strategy=PageLoadStrategy.eager)
        try:
            return _capture(driver, planner)
        finally:
            with suppress(OSError, WebDriverException):
                driver.quit()
    except (OSError, WebDriverException) as error:
        LOGGER.debug("d2core browser attempt failed: %s", type(error).__name__)
        raise D2CoreImportError(INITIALIZATION_TIMEOUT, "d2core browser acquisition timed out") from None


def _capture(driver: WebDriver, planner: D2CoreUrl) -> BrowserSnapshot:
    deadline = time.monotonic() + ATTEMPT_TIMEOUT
    try:
        network = driver.network
    except WebDriverException as error:
        message = "The selected browser cannot expose response bodies"
        raise D2CoreImportError(BROWSER_CAPABILITY, message) from error
    collector = network.add_data_collector(
        data_types=["response"], max_encoded_data_size=100_000_000, collector_type="blob"
    )["collector"]
    pending: list[str] = []
    catalog_versions: list[str] = []

    def on_response(event: dict[str, dict[str, str]]) -> None:
        url = event["response"]["url"]
        if match := CATALOG_URL_REGEX.match(url):
            catalog_versions.append(match[1])
        elif "tcb-api.tencentcloudapi.com" in url:
            pending.append(event["request"]["request"])

    network.add_event_handler("response_started", on_response)
    driver.set_page_load_timeout(ATTEMPT_TIMEOUT)
    try:
        driver.get(planner.canonical)
    except TimeoutException:
        LOGGER.debug("d2core page load timed out; continuing with network capture")

    build: PlannerBuild | None = None
    while time.monotonic() < deadline:
        for request_id in tuple(pending):
            try:
                data = network.get_data(data_type="response", collector=collector, request=request_id)
            except WebDriverException:
                # The body has not arrived yet.
                continue
            pending.remove(request_id)
            build = decode_build(data["bytes"]["value"], planner.build_id) or build
        if build is not None and catalog_versions:
            return BrowserSnapshot(build, catalog_versions[0])
        time.sleep(0.05)
    raise D2CoreImportError(INITIALIZATION_TIMEOUT, "d2core BiDi traffic was not observed")
