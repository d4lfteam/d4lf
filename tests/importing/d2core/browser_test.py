import json
from typing import TYPE_CHECKING

import pytest
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.bidi.network import Network

from src.importing.d2core.browser import acquire_snapshot
from src.importing.d2core.catalog import AFFIX_SCHEMA, fetch_catalog, load_catalog
from src.importing.d2core.errors import (
    BROWSER_CAPABILITY,
    INITIALIZATION_TIMEOUT,
    INTERACTIVE_ACCESS,
    D2CoreImportError,
)
from src.importing.d2core.url import parse_d2core_url

if TYPE_CHECKING:
    from unittest.mock import Mock

    from src.type_aliases import JsonValue

PLANNER = parse_d2core_url("https://d2core.com/d4/planner?bd=offline")
CATALOG_EVENT = {
    "request": {"request": "catalog"},
    "response": {"url": "https://cloudstorage.d2core.com/data/d4/v1/affix_enUS.json?env=prod&v=8"},
}
BUILD_EVENT = {"request": {"request": "build"}, "response": {"url": "https://tcb-api.tencentcloudapi.com/web"}}


def _body(response: JsonValue) -> dict[str, JsonValue]:
    return {"bytes": {"type": "string", "value": json.dumps({"data": {"response_data": json.dumps(response)}})}}


BUILD_DATA = _body({"data": {"_id": "offline", "variants": [{"name": "Default"}]}})


class Browser:
    def __init__(self, mocker) -> None:
        self.now = 0.0
        self.events: list[dict[str, dict[str, str]]] = [BUILD_EVENT, CATALOG_EVENT]
        self.network = mocker.Mock(spec=Network)
        self.network.add_data_collector.return_value = {"collector": "collector"}
        self.network.get_data.return_value = BUILD_DATA
        self.driver = mocker.Mock(network=self.network)
        self.driver.get.side_effect = self.navigate
        mocker.patch("src.importing.d2core.browser.time", monotonic=lambda: self.now, sleep=self.advance)
        self.create: Mock = mocker.patch("src.importing.web.webdriver.Chrome", return_value=self.driver)

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def navigate(self, _url: str) -> None:
        for event in self.events:
            self.network.add_event_handler.call_args.args[1](event)


@pytest.fixture
def browser(mock_ini_loader, mocker) -> Browser:
    return Browser(mocker)


def _assert_failure(browser: Browser, code: str, *, attempts: int) -> None:
    with pytest.raises(D2CoreImportError) as error:
        acquire_snapshot(PLANNER)

    assert error.value.code == code
    assert browser.create.call_count == browser.driver.quit.call_count == attempts


@pytest.mark.selenium
def test_live_d2core_acquisition_contract() -> None:
    snapshot = acquire_snapshot(parse_d2core_url("https://www.d2core.com/d4/planner?bd=2268"))

    assert snapshot.build.variants
    assert load_catalog(fetch_catalog, snapshot.catalog_version, "affix", AFFIX_SCHEMA).affix


def test_acquirer_collects_responses_before_the_full_page_load(browser) -> None:
    def navigate(url: str) -> None:
        browser.navigate(url)
        if browser.create.call_args.kwargs["options"].page_load_strategy == "normal":
            browser.advance(30.0)
            raise TimeoutException

    browser.driver.get.side_effect = navigate

    snapshot = acquire_snapshot(PLANNER)

    assert [variant.name for variant in snapshot.build.variants] == ["Default"]
    assert snapshot.catalog_version == "v1"
    browser.driver.get.assert_called_once_with(PLANNER.canonical)
    browser.network.get_data.assert_called_once()
    browser.driver.quit.assert_called_once()


def test_acquirer_uses_responses_captured_before_a_page_load_timeout(browser) -> None:
    def navigate(url: str) -> None:
        browser.navigate(url)
        raise TimeoutException

    browser.driver.get.side_effect = navigate

    assert acquire_snapshot(PLANNER).catalog_version == "v1"
    browser.create.assert_called_once()


def test_acquirer_polls_until_the_response_body_arrives(browser) -> None:
    browser.network.get_data.side_effect = [WebDriverException(), BUILD_DATA]

    assert acquire_snapshot(PLANNER).build.variants
    assert [call.kwargs["request"] for call in browser.network.get_data.call_args_list] == ["build", "build"]


def test_acquirer_ignores_other_responses_from_the_build_endpoint(browser) -> None:
    browser.events = [BUILD_EVENT, BUILD_EVENT, CATALOG_EVENT]
    browser.network.get_data.side_effect = [BUILD_DATA, _body({"communityPosts": []})]

    assert acquire_snapshot(PLANNER).build.variants


@pytest.mark.parametrize("events", [[BUILD_EVENT], [CATALOG_EVENT]])
def test_acquirer_times_out_twice_without_build_and_catalog(browser, events) -> None:
    browser.events = events

    _assert_failure(browser, INITIALIZATION_TIMEOUT, attempts=2)


def test_acquirer_retries_a_dead_browser(browser) -> None:
    browser.driver.get.side_effect = [WebDriverException(), None]
    browser.driver.quit.side_effect = WebDriverException

    _assert_failure(browser, INITIALIZATION_TIMEOUT, attempts=2)


def test_acquirer_recovers_after_a_failed_start(browser) -> None:
    browser.create.side_effect = [OSError(), browser.driver]

    assert acquire_snapshot(PLANNER).catalog_version == "v1"


def test_acquirer_does_not_retry_a_browser_without_bidi(browser, mocker) -> None:
    type(browser.driver).network = mocker.PropertyMock(side_effect=WebDriverException)

    _assert_failure(browser, BROWSER_CAPABILITY, attempts=1)


def test_acquirer_does_not_wait_or_retry_after_a_terminal_response(browser) -> None:
    browser.events = [BUILD_EVENT]
    browser.network.get_data.return_value = _body({"code": "CAPTCHA_REQUIRED"})

    _assert_failure(browser, INTERACTIVE_ACCESS, attempts=1)
