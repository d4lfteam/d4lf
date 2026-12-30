import typing

import pytest
from lxml.html import fromstring

from src.game_data import GameCatalog
from src.importing import ImportOptions, ImportRequest
from src.importing.d4builds import adapter
from src.importing.d4builds.metadata import BuildPage
from src.importing.pipeline import Variant
from tests.conftest import D4BUILDS_IMPORT_URLS

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture
    from selenium.webdriver.remote.webdriver import WebDriver

URL = "https://d4builds.gg/builds/example-build"


@pytest.mark.parametrize("url", D4BUILDS_IMPORT_URLS)
def test_import_d4builds(url: str, mock_ini_loader: MockerFixture, mocker: MockerFixture) -> None:
    GameCatalog()
    mocker.patch("builtins.open", new=mocker.mock_open())
    request = ImportRequest(
        url=url,
        options=ImportOptions(
            import_aspect_upgrades=True,
            add_to_profiles=False,
            import_greater_affixes=True,
            require_greater_affixes=True,
        ),
    )
    result = adapter.import_d4builds(request)

    assert result is not None
    assert result.source_name == "d4builds"


def test_load_variant_page_waits_before_capturing_hydrated_source(mocker: MockerFixture) -> None:
    events: list[str] = []

    class Driver:
        page_source = property(lambda _self: events.append("read") or "<html><body>Rogue build</body></html>")

        def get(self, url: str) -> None:
            events.append(url)

    mocker.patch("src.importing.web.WebDriverWait")
    mocker.patch("src.importing.web.time.sleep", side_effect=lambda _seconds: events.append("sleep"))

    adapter._load_variant_page(URL, typing.cast("WebDriver", Driver()), wait_for_paperdoll=True)

    assert events == [URL, "sleep", "read"]


def _mock_pages(mocker: MockerFixture, *names_and_texts: tuple[str, str]):
    pages = [
        BuildPage(fromstring(f"<html><body>{text}</body></html>"), "Barbarian", "Bash", "12", name)
        for name, text in names_and_texts
    ]
    mocker.patch("src.importing.web.setup_webdriver")
    return mocker.patch.object(adapter, "_load_variant_page", side_effect=pages)


def test_fetch_variant_discovery_is_bounded(mocker: MockerFixture, caplog) -> None:
    loader = _mock_pages(mocker, *((f"Variant {index}", "build") for index in range(adapter.MAX_VARIANTS + 1)))

    variants = adapter.fetch_variants_d4builds(ImportRequest(URL))

    assert len(variants) == loader.call_count == adapter.MAX_VARIANTS
    assert "Stopped D4Builds variant discovery after 50 variants" in caplog.text


def test_fetch_variant_discovery_keeps_distinct_unnamed_pages(mocker: MockerFixture) -> None:
    loader = _mock_pages(mocker, ("", "one"), ("", "two"), ("", "two"))

    variants = adapter.fetch_variants_d4builds(ImportRequest(URL))

    assert [variant.name for variant in variants] == ["Variant 1", "Variant 2"]
    assert loader.call_count == 3


def test_import_loads_selected_variants(profile_store, mocker: MockerFixture) -> None:
    loader = _mock_pages(mocker, ("One", "one"), ("Three", "three"))
    mocker.patch.object(adapter, "extract_variant", side_effect=lambda page, *_: Variant(name=page.variant_name))
    request = ImportRequest(f"{URL}?var=1", ImportOptions(multi_build=True), variant_selection=("0", "2"))

    result = adapter.import_d4builds(request)

    assert result is not None
    assert result.saved_file_names == ("d4builds_s12_barbarian_bash_one", "d4builds_s12_barbarian_bash_three")
    assert [call.args[0] for call in loader.call_args_list] == [f"{URL}?var=0", f"{URL}?var=2"]


@pytest.mark.parametrize(
    ("url", "expected"), [(URL, f"{URL}?var=3"), (f"{URL}?x=1", f"{URL}?x=1&var=3"), (f"{URL}?var=12", f"{URL}?var=3")]
)
def test_variant_url_sets_variant_index(url: str, expected: str) -> None:
    assert adapter._variant_url(url, 3) == expected
