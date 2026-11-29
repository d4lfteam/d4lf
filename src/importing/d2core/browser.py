"""Bounded Selenium BiDi acquisition of one d2core planner response and its catalog URL."""

import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast
from urllib.parse import urlsplit

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.bidi.network import Network

from src.importing.d2core.envelope import terminal_envelope_code
from src.importing.d2core.errors import (
    BROWSER_CAPABILITY,
    INITIALIZATION_TIMEOUT,
    D2CoreBrowserError,
    D2CoreImportError,
)
from src.importing.web import setup_webdriver

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.d2core.url import D2CoreUrl
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
CATALOG_HOST = "cloudstorage.d2core.com"
CATALOG_PATH_SEGMENT_COUNT = 5
RESPONSE_STARTED = "response_started"


@dataclass(frozen=True, slots=True)
class BrowserSnapshot:
    """One captured body and the catalog URL observed in the same page session."""

    response_body: str | JsonObject
    catalog_url: str


def is_catalog_url(url: str) -> bool:
    parts = urlsplit(url)
    path = parts.path.split("/")
    return (
        parts.scheme.casefold() == "https"
        and parts.hostname == CATALOG_HOST
        and len(path) == CATALOG_PATH_SEGMENT_COUNT
        and path[1:3] == ["data", "d4"]
        and bool(path[3])
        and path[4].casefold().endswith("_enus.json")
    )


def body_matches_build(body: str, build_id: str) -> bool:
    try:
        value = cast("JsonValue", json.loads(body))
        if isinstance(value, Mapping):
            data = value.get("data")
            response_data = data.get("response_data") if isinstance(data, Mapping) else None
            value = cast(
                "JsonValue", json.loads(response_data) if isinstance(response_data, str) else response_data or data
            )
            build = value.get("data") if isinstance(value, Mapping) else None
            return isinstance(build, Mapping) and str(build.get("_id", build.get("id", ""))) == build_id
    except json.JSONDecodeError, TypeError:
        return False
    return False


def create_browser() -> WebDriver:
    """Create the configured headless Chrome, Edge, or Firefox driver."""
    try:
        return setup_webdriver()
    except ValueError as error:
        raise D2CoreBrowserError(BROWSER_CAPABILITY, "The configured browser is unsupported") from error


def acquire_snapshot(
    planner: D2CoreUrl,
    *,
    create_driver: Callable[[], WebDriver] = create_browser,
    observer: SeleniumNetworkObserver | None = None,
    clock: Callable[[], float] = time.monotonic,
    attempt_timeout: float = 30.0,
) -> BrowserSnapshot:
    """Run at most two bounded attempts, always with fresh driver cleanup."""
    observer = observer or SeleniumNetworkObserver()

    def remaining(deadline: float) -> float:
        if (left := deadline - clock()) <= 0:
            raise D2CoreBrowserError(INITIALIZATION_TIMEOUT, "d2core browser acquisition timed out", retryable=True)
        return left

    for attempt in range(2):
        driver: WebDriver | None = None
        deadline = clock() + attempt_timeout
        try:
            driver = create_driver()
            remaining(deadline)
            observer.attach(driver, planner.build_id)
            remaining(deadline)
            driver.set_page_load_timeout(remaining(deadline))
            try:
                driver.get(planner.canonical)
            except TimeoutException:
                LOGGER.debug("d2core page load timed out; continuing with network capture")
            else:
                remaining(deadline)
            return observer.capture(deadline)
        except D2CoreImportError as error:
            if not error.retryable or attempt:
                raise
        except (ConnectionError, TimeoutError, OSError, WebDriverException) as error:
            LOGGER.debug("d2core browser attempt failed: %s", type(error).__name__)
            if attempt:
                raise D2CoreBrowserError(
                    INITIALIZATION_TIMEOUT, "d2core browser acquisition timed out", retryable=True
                ) from None
        finally:
            try:
                observer.detach()
            except Exception:
                LOGGER.debug("Could not detach d2core network observer", exc_info=True)
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    LOGGER.debug("Could not close d2core browser", exc_info=True)
    raise D2CoreBrowserError(INITIALIZATION_TIMEOUT, "d2core browser acquisition failed")


class SeleniumNetworkObserver:
    """Observe response bodies through Selenium's cross-browser BiDi network API."""

    def __init__(
        self, *, clock: Callable[[], float] = time.monotonic, sleeper: Callable[[float], None] = time.sleep
    ) -> None:
        self._handler: int | None = None
        self._collector: JsonValue | None = None
        self._network: Network | None = None
        self._request_ids: list[str] = []
        self._candidates: list[str] = []
        self._catalog_urls: set[str] = set()
        self._clock = clock
        self._sleeper = sleeper
        self._build_id = ""

    def attach(self, driver: WebDriver, build_id: str) -> None:
        try:
            network = getattr(driver, "network", None)
        except WebDriverException:
            network = None
        if not isinstance(network, Network):
            raise D2CoreBrowserError(BROWSER_CAPABILITY, "The selected browser cannot expose response bodies")
        self._build_id = build_id
        self._network = network
        collector = network.add_data_collector(
            data_types=["response"], max_encoded_data_size=100_000_000, collector_type="blob"
        )
        self._collector = collector.get("collector") if isinstance(collector, Mapping) else collector
        self._handler = network.add_event_handler(RESPONSE_STARTED, self._handle_response)

    def capture(self, deadline: float) -> BrowserSnapshot:
        while True:
            if self._candidates and (self._catalog_urls or terminal_envelope_code(self._candidates[-1]) is not None):
                return BrowserSnapshot(self._candidates[-1], next(iter(self._catalog_urls), ""))
            if self._clock() >= deadline:
                break
            self._poll_bodies()
            self._sleeper(0.05)
        raise D2CoreBrowserError(INITIALIZATION_TIMEOUT, "d2core BiDi traffic was not observed", retryable=True)

    def detach(self) -> None:
        network = self._network
        if network is None:
            return
        removal_error: Exception | None = None
        try:
            if self._handler is not None:
                network.remove_event_handler(RESPONSE_STARTED, self._handler)
        except Exception as error:  # ruff: ignore[BLE001] - cleanup must attempt the next release
            removal_error = error
        try:
            if self._collector is not None:
                network.remove_data_collector(self._collector)
        except Exception as error:  # ruff: ignore[BLE001] - cleanup must attempt the next release
            removal_error = removal_error or error
        finally:
            self._handler = None
            self._collector = None
            self._network = None
            self._request_ids.clear()
            self._candidates.clear()
            self._catalog_urls.clear()
            self._build_id = ""
        if removal_error is not None:
            raise removal_error

    def _handle_response(self, event: JsonValue) -> None:
        if not isinstance(event, Mapping):
            return
        response = event.get("response")
        request = event.get("request")
        if not isinstance(response, Mapping) or not isinstance(request, Mapping):
            return
        url = str(response.get("url") or request.get("url") or "")
        if is_catalog_url(url):
            self._catalog_urls.add(url)
        if "tcb-api.tencentcloudapi.com" not in url:
            return
        request_id = request.get("request")
        if request_id is not None and str(request_id) not in self._request_ids:
            self._request_ids.append(str(request_id))

    def _poll_bodies(self) -> None:
        if self._network is None or self._collector is None:
            return
        for request_id in tuple(self._request_ids):
            try:
                data = self._network.get_data(data_type="response", collector=self._collector, request=request_id)
            except WebDriverException:
                continue
            body = data.get("bytes") if isinstance(data, Mapping) else None
            if isinstance(body, bytes):
                body = body.decode("utf-8", errors="replace")
            elif isinstance(body, Mapping) and body.get("type") == "string":
                body = body.get("value")
            if not isinstance(body, str):
                continue
            self._request_ids.remove(request_id)
            if body_matches_build(body, self._build_id) or terminal_envelope_code(body) is not None:
                self._candidates.append(body)
