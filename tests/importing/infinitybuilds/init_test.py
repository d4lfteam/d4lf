from src.importing import ImportOptions, ImportRequest, ImportSourceError
from src.importing.infinitybuilds import InfinityBuildsError, import_infinitybuilds


def test_infinitybuilds_facade_rejects_non_infinitybuilds_urls(mocker) -> None:
    request = ImportRequest(url="https://example.invalid/build", options=ImportOptions())

    mocker.patch("src.importing.web.setup_undetected_webdriver")

    assert import_infinitybuilds(request) is None
    assert issubclass(InfinityBuildsError, Exception)
    assert issubclass(InfinityBuildsError, ImportSourceError)
