import pytest

from src.importing import ImportRequest, ImportSession, UnsupportedImportSourceError, open_session
from src.importing.d2core.errors import INVALID_URL, D2CoreImportError


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://www.maxroll.gg/x", "maxroll"),
        ("https://d4builds.gg/x", "d4builds"),
        ("https://d4guides.gg/x", "d4guides"),
        ("https://infinitybuilds.gg/x", "infinitybuilds"),
        ("https://mobalytics.gg/x", "mobalytics"),
        ("https://d2core.com/d4/planner?bd=offline", "d2core"),
        ("https://www.d2core.com/d4/planner?bd=offline", "d2core"),
    ],
)
def test_open_session_selects_source_by_host(url: str, name: str) -> None:
    session = open_session(url)

    assert session.name == name
    session.close()


@pytest.mark.parametrize("url", ["https://example.invalid/build", "https://notmaxroll.gg/build"])
def test_open_session_rejects_unknown_hosts(url: str) -> None:
    with pytest.raises(UnsupportedImportSourceError):
        open_session(url)


def test_import_reports_source_without_result() -> None:
    session = ImportSession("mobalytics", lambda _request: [], lambda _request: None)

    with pytest.raises(RuntimeError, match="The mobalytics importer did not produce a result"):
        session.import_build(ImportRequest("https://mobalytics.gg/x"))


def test_closed_d2core_session_rejects_requests() -> None:
    url = "https://d2core.com/d4/planner?bd=offline"
    session = open_session(url)
    session.close()

    with pytest.raises(D2CoreImportError, match="session is closed"):
        session.fetch_variants(ImportRequest(url))


@pytest.mark.parametrize(
    "url",
    [
        "https://d2core.com/not-planner?bd=offline",
        "https://user:password@d2core.com/d4/planner?bd=offline",
        "https://d2core.com:443/d4/planner?bd=offline",
        "https://d2core.com:notaport/d4/planner?bd=offline",
        "https://d2core.com/d4/planner?bd=offline#fragment",
        "https://d2core.com/d4/planner?bd=offline&bd=other",
    ],
)
def test_open_session_rejects_unsafe_d2core_urls_with_stable_code(url: str) -> None:
    with pytest.raises(D2CoreImportError) as error:
        open_session(url)

    assert error.value.code == INVALID_URL
