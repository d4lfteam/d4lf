import functools
import json
import logging
import time
from http import HTTPStatus
from typing import TYPE_CHECKING, cast

import httpx2
from lxml.html import HTMLParser, fromstring
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chromium.options import ChromiumOptions
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.options import PageLoadStrategy
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.wait import WebDriverWait
from seleniumbase import Driver

from src.settings import BrowserType, get_settings

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from lxml import etree
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.webelement import WebElement

    from src.importing.contracts import ImportRequest
    from src.type_aliases import JsonValue

LOGGER = logging.getLogger(__name__)
# Own child logger so the importer window can show URL hints without the retry noise of LOGGER.
URL_LOGGER = logging.getLogger(f"{__name__}.validation")
HEADERS = {"User-Agent": "Diablo 4 Loot Filter - Profile Importer"}


def get_with_retry(url: str) -> httpx2.Response:
    for _ in range(10):
        try:
            response = httpx2.get(url, headers=HEADERS)
        except httpx2.RequestError:
            LOGGER.debug(f"Request {url} timed out, retrying...")
            continue
        if response.status_code != HTTPStatus.OK:
            LOGGER.debug(f"Request {url} failed with status code {response.status_code}, retrying...")
            continue
        return response
    LOGGER.error(msg := f"Failed to get a successful response after 10 attempts: {url=}")
    raise ConnectionError(msg)


_FETCH_SCRIPT = """
const done = arguments[arguments.length - 1];
fetch(arguments[0]).then(async (r) => done([r.status, await r.text()])).catch((e) => done([0, String(e)]));
"""


# Runs the request inside the browser so it carries the session's Cloudflare clearance.
def get_json_in_browser(driver: WebDriver, url: str) -> JsonValue:
    for _ in range(3):
        try:
            status, body = driver.execute_async_script(_FETCH_SCRIPT, url)
        except TimeoutException:
            LOGGER.debug(f"Browser request {url} timed out, retrying...")
            continue
        if status == HTTPStatus.OK:
            return cast("JsonValue", json.loads(body))
        LOGGER.debug(f"Browser request {url} failed with status code {status}, retrying...")
    LOGGER.error(msg := f"Failed to get a successful browser response after 3 attempts: {url=}")
    raise ConnectionError(msg)


def validated_url(request: ImportRequest, *base_urls: str, hint: str) -> str | None:
    if any(base_url in request.url for base_url in base_urls):
        return request.url
    URL_LOGGER.error("Invalid url, please use %s", hint)
    return None


def load_page(
    driver: WebDriver,
    url: str,
    *,
    wait_xpaths: Sequence[str],
    timeout: float = 10,
    ready: Callable[[WebDriver], bool] | None = None,
    settle_seconds: float = 0,
) -> etree._Element:
    driver.get(url)
    wait = WebDriverWait(driver, timeout)
    for xpath in wait_xpaths:
        wait.until(ec.presence_of_element_located((By.XPATH, xpath)))
    if ready is not None:
        wait.until(ready)
    if settle_seconds:
        time.sleep(settle_seconds)
    return fromstring(driver.page_source, parser=HTMLParser())


def hover_and_get_tooltip_html(
    driver: WebDriver, element: WebElement, tooltip_css: str, warn_on_timeout: bool = True
) -> str:
    driver.execute_script("document.querySelectorAll('[data-tippy-root]').forEach((node) => node.remove());")
    ActionChains(driver).move_to_element(element).perform()
    driver.execute_script(
        "arguments[0].dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));arguments[0].dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));",
        element,
    )
    try:
        tooltip = WebDriverWait(driver, 2).until(ec.presence_of_element_located((By.CSS_SELECTOR, tooltip_css)))
    except TimeoutException:
        if warn_on_timeout:
            LOGGER.warning("Unable to read tooltip for selector %s.", tooltip_css)
        return ""
    return tooltip.get_attribute("outerHTML") or ""


def _retry_twice[R](call: Callable[[], R]) -> R:
    try:
        return call()
    except Exception:
        LOGGER.exception("An error occurred while importing. Retrying...")
    try:
        return call()
    except Exception:
        LOGGER.exception("An error occurred while importing. Retrying...")
        raise


def retry_importer[R](func: Callable[[ImportRequest], R]) -> Callable[[ImportRequest], R]:
    @functools.wraps(func)
    def wrapper(request: ImportRequest) -> R:
        return _retry_twice(lambda: func(request))

    return wrapper


def _with_browser[R](
    func: Callable[[ImportRequest, WebDriver], R],
    *,
    undetected: bool = False,
    strategy: PageLoadStrategy = PageLoadStrategy.normal,
) -> Callable[[ImportRequest], R]:
    @functools.wraps(func)
    def wrapper(request: ImportRequest) -> R:
        driver = setup_undetected_webdriver() if undetected else setup_webdriver(page_load_strategy=strategy)
        try:
            return _retry_twice(lambda: func(request, driver))
        finally:
            driver.quit()

    return wrapper


def retry_browser_importer[R](func: Callable[[ImportRequest, WebDriver], R]) -> Callable[[ImportRequest], R]:
    return _with_browser(func)


def retry_eager_browser_importer[R](func: Callable[[ImportRequest, WebDriver], R]) -> Callable[[ImportRequest], R]:
    return _with_browser(func, strategy=PageLoadStrategy.eager)


# For sites behind Cloudflare bot protection, which blocks plain Selenium. Always uses Chrome, because
# SeleniumBase UC mode does not support the other browsers.
def retry_undetected_browser_importer[R](func: Callable[[ImportRequest, WebDriver], R]) -> Callable[[ImportRequest], R]:
    return _with_browser(func, undetected=True)


def _chromium_options[O: ChromiumOptions](options: O, page_load_strategy: PageLoadStrategy) -> O:
    options.enable_bidi = True
    options.page_load_strategy = page_load_strategy
    options.add_argument("--headless=new")
    options.add_argument("log-level=3")
    options.add_argument(f"--user-agent={HEADERS['User-Agent']}")
    return options


def setup_webdriver(*, page_load_strategy: PageLoadStrategy = PageLoadStrategy.normal) -> WebDriver:
    match get_settings().general.browser:
        case BrowserType.edge:
            return webdriver.Edge(options=_chromium_options(webdriver.EdgeOptions(), page_load_strategy))
        case BrowserType.chrome:
            return webdriver.Chrome(options=_chromium_options(webdriver.ChromeOptions(), page_load_strategy))
        case BrowserType.firefox:
            options = webdriver.FirefoxOptions()
            options.enable_bidi = True
            options.page_load_strategy = page_load_strategy
            options.add_argument("--headless")
            options.set_preference("general.useragent.override", HEADERS["User-Agent"])
            return webdriver.Firefox(options=options)


def setup_undetected_webdriver(*, page_load_strategy: PageLoadStrategy = PageLoadStrategy.normal) -> WebDriver:
    return Driver(uc=True, headless=True, page_load_strategy=page_load_strategy.value)
