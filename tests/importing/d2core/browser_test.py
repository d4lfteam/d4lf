import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Never, cast, override

import pytest
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.bidi.network import Network

from src.importing.d2core.browser import BrowserSnapshot, SeleniumNetworkObserver, acquire_snapshot
from src.importing.d2core.catalog import CatalogStore, observed_catalog_version
from src.importing.d2core.envelope import decode_build_envelope
from src.importing.d2core.errors import BROWSER_CAPABILITY, INITIALIZATION_TIMEOUT, D2CoreBrowserError
from src.importing.d2core.url import parse_d2core_url

if TYPE_CHECKING:
    from collections.abc import Callable

    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonValue

BUILD_BODY = json.dumps({"data": {"response_data": json.dumps({"data": {"_id": "offline"}})}})
BUILD_DATA = {"bytes": {"type": "string", "value": BUILD_BODY}}
CATALOG_URL = "https://cloudstorage.d2core.com/data/d4/v1/affix_enUS.json"
CATALOG_EVENT = {"request": {"request": "catalog"}, "response": {"url": CATALOG_URL}}
TCB_URL = "https://tcb-api.tencentcloudapi.com/web"
TCB_EVENT = {"request": {"request": "request", "url": TCB_URL}, "response": {"url": TCB_URL}}
PLANNER = parse_d2core_url("https://d2core.com/d4/planner?bd=offline")


class Clock:
    value = 0

    def __call__(self) -> int:
        self.value += 1
        return self.value


@pytest.fixture
def network(mocker):
    network = mocker.Mock(spec=Network)
    network.add_data_collector.return_value = {"collector": "collector"}
    network.add_event_handler.side_effect = lambda _event, callback: callback
    network.get_data.return_value = BUILD_DATA
    return network


def _attached_observer(network, *events: JsonValue, clock: Callable[[], float] = lambda: 0) -> SeleniumNetworkObserver:
    observer = SeleniumNetworkObserver(clock=clock, sleeper=lambda _: None)
    observer.attach(cast("WebDriver", SimpleNamespace(network=network)), "offline")
    handler = network.add_event_handler.call_args.args[1]
    for event in events:
        handler(event)
    return observer


@pytest.mark.selenium
def test_live_d2core_acquisition_contract() -> None:
    planner = parse_d2core_url("https://www.d2core.com/d4/planner?bd=2268")
    snapshot = acquire_snapshot(planner)
    build = decode_build_envelope(snapshot.response_body, planner.build_id)
    catalogs = CatalogStore(version=observed_catalog_version(snapshot.catalog_url))

    assert build["_id"] == "2268"
    variants = build["variants"]
    assert isinstance(variants, list)
    assert variants
    assert catalogs.load("affix")


def test_acquirer_collects_responses_before_the_full_page_load(network, mock_ini_loader, mocker) -> None:
    now = 0.0
    driver = mocker.Mock(network=network)
    chrome = mocker.patch("src.importing.web.webdriver.Chrome", return_value=driver)

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    def navigate(_url: str) -> None:
        handler = network.add_event_handler.call_args.args[1]
        handler(TCB_EVENT)
        handler(CATALOG_EVENT)
        if chrome.call_args.kwargs["options"].page_load_strategy == "normal":
            advance(30.0)
            raise TimeoutException

    driver.get.side_effect = navigate
    observer = SeleniumNetworkObserver(clock=lambda: now, sleeper=advance)

    snapshot = acquire_snapshot(PLANNER, observer=observer, clock=lambda: now)

    assert snapshot == BrowserSnapshot(BUILD_BODY, CATALOG_URL)
    network.get_data.assert_called_once()


def test_bidi_timeout_is_retryable() -> None:
    observer = SeleniumNetworkObserver(clock=lambda: 1, sleeper=lambda _: None)

    with pytest.raises(D2CoreBrowserError) as error:
        observer.capture(0)

    assert error.value.code == INITIALIZATION_TIMEOUT
    assert error.value.retryable


def test_bidi_does_not_finish_success_before_catalog_arrives(network) -> None:
    observer = _attached_observer(network, TCB_EVENT, clock=Clock())

    with pytest.raises(D2CoreBrowserError) as error:
        observer.capture(2)

    assert error.value.code == INITIALIZATION_TIMEOUT


def test_bidi_polls_delayed_response_body_from_passive_event(network) -> None:
    observer = _attached_observer(network, CATALOG_EVENT, TCB_EVENT, clock=Clock())
    network.get_data.side_effect = [WebDriverException(), BUILD_DATA]

    snapshot = observer.capture(5)

    assert snapshot == BrowserSnapshot(BUILD_BODY, CATALOG_URL)
    assert [call.kwargs["request"] for call in network.get_data.call_args_list] == ["request", "request"]


def test_bidi_detach_clears_captured_state(network) -> None:
    observer = _attached_observer(network, CATALOG_EVENT, TCB_EVENT)
    observer.capture(1)

    observer.detach()

    with pytest.raises(D2CoreBrowserError):
        observer.capture(0)


def test_attach_rejects_driver_without_bidi_network() -> None:
    class NoBidiDriver:
        @property
        def network(self) -> Never:
            raise WebDriverException

    observer = SeleniumNetworkObserver(clock=lambda: 0, sleeper=lambda _: None)

    with pytest.raises(D2CoreBrowserError) as error:
        observer.attach(cast("WebDriver", NoBidiDriver()), "offline")

    assert error.value.code == BROWSER_CAPABILITY


def test_bidi_observer_captures_body(network) -> None:
    observer = _attached_observer(network, CATALOG_EVENT, TCB_EVENT)

    assert observer.capture(1) == BrowserSnapshot(BUILD_BODY, CATALOG_URL)


@dataclass
class FakeDriver:
    number: int
    page_load_timeout: bool = False
    quit_fails: bool = False
    closed: bool = False

    def set_page_load_timeout(self, timeout: float) -> None:
        assert timeout > 0

    def get(self, url: str) -> None:
        if self.page_load_timeout:
            raise TimeoutException
        self.url = url

    def quit(self) -> None:
        if self.quit_fails:
            raise WebDriverException
        self.closed = True


class FakeFactory:
    def __init__(self, *, page_load_timeout: bool = False, quit_fails: bool = False) -> None:
        self.drivers: list[FakeDriver] = []
        self.page_load_timeout = page_load_timeout
        self.quit_fails = quit_fails

    def __call__(self) -> WebDriver:
        self.drivers.append(
            FakeDriver(len(self.drivers) + 1, page_load_timeout=self.page_load_timeout, quit_fails=self.quit_fails)
        )
        return cast("WebDriver", self.drivers[-1])


class FakeObserver(SeleniumNetworkObserver):
    def __init__(self, *, fail_once: bool = False, capable: bool = True) -> None:
        super().__init__()
        self.fail_once = fail_once
        self.capable = capable
        self.attached: list[int] = []
        self.detached: list[int] = []
        self.captures = 0

    @override
    def attach(self, driver: WebDriver, build_id: str) -> None:
        self.attached.append(cast("FakeDriver", driver).number)
        if not self.capable:
            raise D2CoreBrowserError(BROWSER_CAPABILITY, "The selected browser cannot expose response bodies")

    @override
    def capture(self, deadline: float) -> BrowserSnapshot:
        self.captures += 1
        if self.fail_once and self.captures == 1:
            raise D2CoreBrowserError(INITIALIZATION_TIMEOUT, "transient", retryable=True)
        return BrowserSnapshot(response_body={"data": {}}, catalog_url=CATALOG_URL)

    @override
    def detach(self) -> None:
        self.detached.append(self.attached[-1])


def test_acquirer_retries_once_with_fresh_driver_and_cleans_both_attempts() -> None:
    factory = FakeFactory()
    observer = FakeObserver(fail_once=True)

    result = acquire_snapshot(PLANNER, create_driver=factory, observer=observer)

    assert result.catalog_url == CATALOG_URL
    assert [driver.number for driver in factory.drivers] == [1, 2]
    assert all(driver.closed for driver in factory.drivers)
    assert observer.attached == [1, 2]
    assert observer.detached == [1, 2]


def test_acquirer_retries_when_closing_a_dead_browser_fails() -> None:
    factory = FakeFactory(quit_fails=True)
    observer = FakeObserver(fail_once=True)

    result = acquire_snapshot(PLANNER, create_driver=factory, observer=observer)

    assert result.catalog_url == CATALOG_URL
    assert [driver.number for driver in factory.drivers] == [1, 2]


def test_acquirer_gives_up_after_two_transient_failures() -> None:
    factory = FakeFactory()

    class FailingObserver(FakeObserver):
        @override
        def capture(self, deadline: float) -> Never:
            raise OSError

    with pytest.raises(D2CoreBrowserError) as error:
        acquire_snapshot(PLANNER, create_driver=factory, observer=FailingObserver())

    assert error.value.code == INITIALIZATION_TIMEOUT
    assert error.value.retryable
    assert [driver.closed for driver in factory.drivers] == [True, True]


def test_acquirer_does_not_retry_capability_failure() -> None:
    factory = FakeFactory()

    with pytest.raises(D2CoreBrowserError) as error:
        acquire_snapshot(PLANNER, create_driver=factory, observer=FakeObserver(capable=False))

    assert error.value.code == BROWSER_CAPABILITY
    assert len(factory.drivers) == 1
    assert factory.drivers[0].closed


def test_acquirer_captures_ready_snapshot_after_page_load_timeout() -> None:
    factory = FakeFactory(page_load_timeout=True)
    observer = FakeObserver()

    snapshot = acquire_snapshot(
        parse_d2core_url("https://www.d2core.com/d4/planner?bd=offline"), create_driver=factory, observer=observer
    )

    assert snapshot.catalog_url == CATALOG_URL
    assert observer.captures == 1
    assert len(factory.drivers) == 1


@pytest.mark.parametrize("error_code", ["PRIVATE_BUILD", "CAPTCHA_REQUIRED", "INVALID_APP_SIGN"])
def test_acquirer_accepts_terminal_cloudbase_error_without_catalog_or_retry(error_code: str) -> None:
    factory = FakeFactory()
    body = json.dumps({"data": {"response_data": json.dumps({"code": error_code})}})

    class ErrorObserver(FakeObserver):
        @override
        def capture(self, deadline: float) -> BrowserSnapshot:
            return BrowserSnapshot(response_body=body, catalog_url="")

    snapshot = acquire_snapshot(PLANNER, create_driver=factory, observer=ErrorObserver())

    assert not snapshot.catalog_url
    assert len(factory.drivers) == 1
