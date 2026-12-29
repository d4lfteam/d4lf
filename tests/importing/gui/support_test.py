import pytest

from src.importing import ImportRequest, ImportSession, VariantMetadata
from src.importing.d4builds.metadata import D4BuildsError
from src.importing.gui.support import fetch_variants_worker, import_worker

REQUEST = ImportRequest("https://d4builds.gg/builds/example")


def test_workers_run_session_and_emit_finished() -> None:
    variants = [VariantMetadata("1", "One")]
    imported: list[ImportRequest] = []
    session = ImportSession("d4builds", lambda _request: variants, imported.append)
    emitted: list[list[VariantMetadata]] = []
    finished: list[str] = []

    fetch_worker = fetch_variants_worker(REQUEST, lambda: finished.append("fetch"), session)
    fetch_worker.signals.variants_extracted.connect(emitted.append)
    fetch_worker.run()
    import_worker(REQUEST, lambda: finished.append("import"), session).run()

    assert emitted == [variants]
    assert imported == [REQUEST]
    assert finished == ["fetch", "import"]


@pytest.mark.parametrize(
    ("error", "logged"),
    [
        (D4BuildsError("No variants could be extracted"), []),
        (RuntimeError("boom"), ["Fetch variants worker failed", "Import worker failed"]),
    ],
)
def test_workers_only_log_unexpected_errors(mocker, caplog, error: Exception, logged: list[str]) -> None:
    failing = mocker.Mock(side_effect=error)
    session = ImportSession("d4builds", failing, failing)

    fetch_variants_worker(REQUEST, lambda: None, session).run()
    import_worker(REQUEST, lambda: None, session).run()

    assert failing.call_count == 2
    assert [record.message for record in caplog.records if record.levelname == "ERROR"] == logged
