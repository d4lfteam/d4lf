from typing import Never

import pytest
from selenium.common.exceptions import TimeoutException

from src.importing.contracts import ImportRequest
from src.importing.web import (
    get_json_in_browser,
    load_page,
    retry_browser_importer,
    retry_importer,
    retry_undetected_browser_importer,
    validated_url,
)


def test_get_json_in_browser_retries_until_ok_and_parses_body(mocker) -> None:
    driver = mocker.Mock()
    driver.execute_async_script.side_effect = [[403, "<html>blocked</html>"], [200, '{"dataset": {"a": 1}}']]

    assert get_json_in_browser(driver, "https://example.test/api") == {"dataset": {"a": 1}}
    assert driver.execute_async_script.call_count == 2
    assert driver.execute_async_script.call_args.args[1] == "https://example.test/api"


def test_get_json_in_browser_raises_after_exhausting_retries(mocker) -> None:
    driver = mocker.Mock()
    driver.execute_async_script.return_value = [403, ""]

    with pytest.raises(ConnectionError):
        get_json_in_browser(driver, "https://example.test/api")


def test_get_json_in_browser_raises_connection_error_when_script_times_out(mocker) -> None:
    driver = mocker.Mock()
    driver.execute_async_script.side_effect = TimeoutException

    with pytest.raises(ConnectionError):
        get_json_in_browser(driver, "https://example.test/api")
    assert driver.execute_async_script.call_count == 3


def test_retry_browser_importer_closes_its_browser_after_exhausting_retries(mocker) -> None:
    driver = mocker.Mock()
    setup = mocker.patch("src.importing.web.setup_webdriver", return_value=driver)
    request = ImportRequest("https://example.invalid")
    errors = [RuntimeError("initial fixture failure"), RuntimeError("final Maxroll schema failure")]
    calls = []

    @retry_browser_importer
    def failing_import(received_request: ImportRequest, received_driver) -> Never:
        calls.append((received_request, received_driver))
        raise errors[len(calls) - 1]

    with pytest.raises(RuntimeError) as exc_info:
        failing_import(request)

    assert exc_info.value is errors[-1]
    assert calls == [(request, driver), (request, driver)]
    setup.assert_called_once_with(page_load_strategy="normal")
    driver.quit.assert_called_once_with()


def test_retry_undetected_browser_importer_uses_undetected_browser(mocker) -> None:
    driver = mocker.Mock()
    setup = mocker.patch("src.importing.web.setup_undetected_webdriver", return_value=driver)
    request = ImportRequest("https://example.invalid")

    @retry_undetected_browser_importer
    def importer(_request: ImportRequest, received_driver) -> object:
        return received_driver

    assert importer(request) is driver
    setup.assert_called_once_with()
    driver.quit.assert_called_once_with()


def test_retry_importer_returns_the_result_of_the_retry() -> None:
    results = iter([RuntimeError("first"), None])

    @retry_importer
    def flaky_import(_request: ImportRequest) -> None:
        if isinstance(result := next(results), Exception):
            raise result
        return result

    assert flaky_import(ImportRequest("https://example.invalid")) is None


def test_validated_url_accepts_any_matching_base_url() -> None:
    request = ImportRequest(" https://maxroll.gg/d4/planner/abc\n")

    assert validated_url(
        request, "https://maxroll.gg/d4/build-guides/", "https://maxroll.gg/d4/planner/", hint="x"
    ) == ("https://maxroll.gg/d4/planner/abc")


def test_validated_url_logs_hint_and_rejects_foreign_url(caplog) -> None:
    with caplog.at_level("ERROR"):
        assert (
            validated_url(ImportRequest("https://example.invalid/x"), "https://d4builds.gg/", hint="a d4builds url")
            is None
        )

    assert "Invalid url, please use a d4builds url" in caplog.text


def test_load_page_waits_for_each_condition_then_parses(mocker) -> None:
    wait = mocker.patch("src.importing.web.WebDriverWait").return_value
    driver = mocker.Mock(page_source="<html><body><p>hi</p></body></html>")
    ready = mocker.Mock(name="ready")

    page = load_page(driver, "https://x", wait_xpaths=("//a", "//b"), timeout=15, ready=ready)

    driver.get.assert_called_once_with("https://x")
    assert wait.until.call_count == 3
    assert wait.until.call_args.args == (ready,)
    assert page.findtext(".//p") == "hi"
