import pytest

from src.importing import ImportRequest, ImportResult, ImportSession, VariantMetadata
from src.importing.d4builds.metadata import D4BuildsError
from src.importing.gui.support import fetch_variants_worker, import_worker
from src.profiles import ProfileModel

REQUEST = ImportRequest("https://d4builds.gg/builds/example")


def test_workers_run_session_and_emit_finished(caplog) -> None:
    variants = [VariantMetadata("1", "One")]
    imported: list[ImportRequest] = []

    def record_import(request: ImportRequest) -> ImportResult:
        imported.append(request)
        return ImportResult(source_name="d4builds", selected_variant="One", profile=ProfileModel(name="profile"))

    session = ImportSession("d4builds", lambda _request: variants, record_import)
    emitted: list[list[VariantMetadata]] = []
    finished: list[str] = []

    fetch_worker = fetch_variants_worker(REQUEST, lambda: finished.append("fetch"), session)
    fetch_worker.signals.variants_extracted.connect(emitted.append)
    fetch_worker.run()
    import_worker(REQUEST, lambda: finished.append("import"), session).run()

    assert emitted == [variants]
    assert imported == [REQUEST]
    assert finished == ["fetch", "import"]
    assert not [record for record in caplog.records if record.levelname == "ERROR"]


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
