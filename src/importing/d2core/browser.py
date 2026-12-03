import logging
import time
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, cast

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.options import PageLoadStrategy

from src.importing.d2core.catalog import is_catalog_url
from src.importing.d2core.envelope import envelope_build_id, terminal_envelope_code
from src.importing.d2core.errors import (
    BROWSER_CAPABILITY,
    INITIALIZATION_TIMEOUT,
    D2CoreBrowserError,
    D2CoreImportError,
)
from src.importing.web import setup_webdriver

if TYPE_CHECKING:
    from collections.abc import Callable

    from selenium.webdriver.common.bidi.network import Network
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.importing.d2core.url import D2CoreUrl
    from src.type_aliases import JsonObject

LOGGER = logging.getLogger(__name__)
RESPONSE_STARTED = "response_started"
_CREATE_DRIVER = partial(setup_webdriver, page_load_strategy=PageLoadStrategy.eager)


@dataclass(frozen=True, slots=True)
class BrowserSnapshot:
    response_body: str | JsonObject
    catalog_url: str


def acquire_snapshot(
    planner: D2CoreUrl,
    *,
    create_driver: Callable[[], WebDriver] = _CREATE_DRIVER,
    observer: SeleniumNetworkObserver | None = None,
    clock: Callable[[], float] = time.monotonic,
    attempt_timeout: float = 30.0,
) -> BrowserSnapshot:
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
        except (OSError, WebDriverException) as error:
            LOGGER.debug("d2core browser attempt failed: %s", type(error).__name__)
            if attempt:
                raise D2CoreBrowserError(
                    INITIALIZATION_TIMEOUT, "d2core browser acquisition timed out", retryable=True
                ) from None
        finally:
            observer.detach()
            if driver is not None:
                try:
                    driver.quit()
                except OSError, WebDriverException:
                    LOGGER.debug("Could not close d2core browser", exc_info=True)
    raise D2CoreBrowserError(INITIALIZATION_TIMEOUT, "d2core browser acquisition failed")


class SeleniumNetworkObserver:
    def __init__(
        self, *, clock: Callable[[], float] = time.monotonic, sleeper: Callable[[float], None] = time.sleep
    ) -> None:
        self._collector: str | None = None
        self._network: Network | None = None
        self._request_ids: list[str] = []
        self._candidates: list[str] = []
        self._catalog_urls: set[str] = set()
        self._clock = clock
        self._sleeper = sleeper
        self._build_id = ""

    def attach(self, driver: WebDriver, build_id: str) -> None:
        try:
            network = driver.network
        except WebDriverException as error:
            message = "The selected browser cannot expose response bodies"
            raise D2CoreBrowserError(BROWSER_CAPABILITY, message) from error
        self._build_id = build_id
        self._network = network
        self._collector = network.add_data_collector(
            data_types=["response"], max_encoded_data_size=100_000_000, collector_type="blob"
        )["collector"]
        network.add_event_handler(RESPONSE_STARTED, self._handle_response)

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
        self._collector = None
        self._network = None
        self._request_ids.clear()
        self._candidates.clear()
        self._catalog_urls.clear()
        self._build_id = ""

    def _handle_response(self, event: JsonObject) -> None:
        url = str(cast("JsonObject", event["response"])["url"])
        request_id = str(cast("JsonObject", event["request"])["request"])
        if is_catalog_url(url):
            self._catalog_urls.add(url)
        elif "tcb-api.tencentcloudapi.com" in url and request_id not in self._request_ids:
            self._request_ids.append(request_id)

    def _poll_bodies(self) -> None:
        if self._network is None or self._collector is None:
            return
        for request_id in tuple(self._request_ids):
            try:
                data = self._network.get_data(data_type="response", collector=self._collector, request=request_id)
            except WebDriverException:
                continue
            data_bytes = data.get("bytes", {})
            if data_bytes.get("type") != "string":
                continue
            body = data_bytes["value"]
            self._request_ids.remove(request_id)
            if envelope_build_id(body) == self._build_id or terminal_envelope_code(body) is not None:
                self._candidates.append(body)
