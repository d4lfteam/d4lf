import json
import os
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Never, cast, override

import pytest
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.bidi.network import Network

from src.importing.d2core.browser import (
    BrowserSnapshot,
    SeleniumNetworkObserver,
    acquire_snapshot,
    body_matches_build,
    create_browser,
    is_catalog_url,
)
from src.importing.d2core.catalog import CatalogStore, HttpCatalogTransport, observed_catalog_version
from src.importing.d2core.envelope import decode_build_envelope
from src.importing.d2core.errors import BROWSER_CAPABILITY, INITIALIZATION_TIMEOUT, D2CoreBrowserError
from src.importing.d2core.url import parse_d2core_url

if TYPE_CHECKING:
    from collections.abc import Callable

    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonValue

BUILD_BODY = json.dumps({"data": {"response_data": json.dumps({"data": {"_id": "offline"}})}})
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
    network.get_data.return_value = {"bytes": BUILD_BODY}
    return network


def _attached_observer(network, *events: JsonValue, clock: Callable[[], float] = lambda: 0) -> SeleniumNetworkObserver:
    observer = SeleniumNetworkObserver(clock=clock, sleeper=lambda _: None)
    observer.attach(cast("WebDriver", SimpleNamespace(network=network)), "offline")
    handler = network.add_event_handler.call_args.args[1]
    for event in events:
        handler(event)
    return observer


def test_capture_helpers_require_versioned_english_catalog_and_build() -> None:
    assert is_catalog_url("https://cloudstorage.d2core.com/data/d4/v1/affix_enUS.json?env=prod&v=8")
    assert not is_catalog_url("https://cloudstorage.d2core.com/data/d4/affix_enUS.json")
    assert body_matches_build(BUILD_BODY, "offline")
    assert not body_matches_build(BUILD_BODY, "other")


@pytest.mark.selenium
def test_live_d2core_acquisition_contract() -> None:
    if os.getenv("D4LF_D2CORE_SMOKE") != "1":
        pytest.skip("Set D4LF_D2CORE_SMOKE=1 to run the live d2core smoke test")

    planner = parse_d2core_url("https://www.d2core.com/d4/planner?bd=2268")
    snapshot = acquire_snapshot(planner)
    build = decode_build_envelope(snapshot.response_body, planner.build_id)
    catalogs = CatalogStore(version=observed_catalog_version(snapshot.catalog_url), transport=HttpCatalogTransport())

    assert build["_id"] == "2268"
    variants = build["variants"]
    assert isinstance(variants, list)
    assert variants
    assert catalogs.load("affix")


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
    network.get_data.side_effect = [WebDriverException(), {"bytes": BUILD_BODY}]

    snapshot = observer.capture(5)

    assert snapshot == BrowserSnapshot(BUILD_BODY, CATALOG_URL)
    assert [call.kwargs["request"] for call in network.get_data.call_args_list] == ["request", "request"]


def test_bidi_detach_attempts_both_removals_and_clears_state(network) -> None:
    observer = _attached_observer(network, CATALOG_EVENT, TCB_EVENT)
    network.remove_event_handler.side_effect = RuntimeError
    observer.capture(1)

    with pytest.raises(RuntimeError):
        observer.detach()

    network.remove_data_collector.assert_called_once_with("collector")
    with pytest.raises(D2CoreBrowserError):
        observer.capture(0)


def test_attach_rejects_driver_without_bidi_network() -> None:
    observer = SeleniumNetworkObserver(clock=lambda: 0, sleeper=lambda _: None)

    with pytest.raises(D2CoreBrowserError) as error:
        observer.attach(cast("WebDriver", SimpleNamespace()), "offline")

    assert error.value.code == BROWSER_CAPABILITY
    observer.detach()


def test_bidi_observer_captures_body_and_releases_listener(network) -> None:
    observer = _attached_observer(network, CATALOG_EVENT, TCB_EVENT)
    handler = network.add_event_handler.call_args.args[1]

    snapshot = observer.capture(1)
    observer.detach()

    assert snapshot == BrowserSnapshot(BUILD_BODY, CATALOG_URL)
    network.remove_event_handler.assert_called_once_with("response_started", handler)


@dataclass
class FakeDriver:
    number: int
    page_load_timeout: bool = False
    closed: bool = False

    def set_page_load_timeout(self, timeout: float) -> None:
        assert timeout > 0

    def get(self, url: str) -> None:
        if self.page_load_timeout:
            raise TimeoutException
        self.url = url

    def quit(self) -> None:
        self.closed = True


class FakeFactory:
    def __init__(self, *, page_load_timeout: bool = False) -> None:
        self.drivers: list[FakeDriver] = []
        self.page_load_timeout = page_load_timeout

    def __call__(self) -> WebDriver:
        self.drivers.append(FakeDriver(len(self.drivers) + 1, page_load_timeout=self.page_load_timeout))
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


def test_create_browser_delegates_driver_creation_to_shared_importer_setup(mocker) -> None:
    driver = FakeDriver(1)
    setup = mocker.patch("src.importing.d2core.browser.setup_webdriver", return_value=driver)

    assert create_browser() is driver
    setup.assert_called_once_with()


def test_create_browser_translates_shared_unsupported_browser_error(mocker) -> None:
    mocker.patch("src.importing.d2core.browser.setup_webdriver", side_effect=ValueError("Unsupported browser"))

    with pytest.raises(D2CoreBrowserError) as error:
        create_browser()

    assert error.value.code == BROWSER_CAPABILITY
