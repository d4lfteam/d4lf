from typing import Never

from src.importing.contracts import ImportOptions, ImportRequest, ImportSession


def test_import_request_strips_url() -> None:
    request = ImportRequest("  https://example.invalid/build\n")

    assert request.url == "https://example.invalid/build"


def test_import_options_include_charms_and_seals_by_default() -> None:
    options = ImportOptions()

    assert options.import_charms
    assert options.import_seals


def test_import_session_retains_source_and_closes_idempotently() -> None:
    class FakeSource:
        name = "fixture"
        close_calls = 0

        def fetch_variants(self, request):
            return []

        def import_build(self, request) -> Never:
            raise AssertionError

        def close(self) -> None:
            self.close_calls += 1

    source = FakeSource()
    session = ImportSession(source)

    session.close()
    session.close()

    assert source.close_calls == 1
    assert session.closed
