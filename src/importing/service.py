from collections.abc import Callable
from urllib.parse import urlparse

from src.importing.contracts import ImportRequest, ImportResult, ImportSession, ImportSource, VariantMetadata
lazy from src.importing.d2core import D2CoreImportSource, parse_d2core_url
lazy from src.importing.d4builds import fetch_variants_d4builds, import_d4builds
lazy from src.importing.d4guides import D4GuidesImportSource
lazy from src.importing.infinitybuilds import fetch_variants_infinitybuilds, import_infinitybuilds
lazy from src.importing.maxroll import fetch_variants_maxroll, import_maxroll
lazy from src.importing.mobalytics import fetch_variants_mobalytics, import_mobalytics

ImportCallable = Callable[[ImportRequest], ImportResult | None]
VariantFetcher = Callable[[ImportRequest], list[VariantMetadata]]


class UnsupportedImportSourceError(ValueError):
    pass


class _SelectedSource:
    def __init__(self, name: str, importer: ImportCallable, fetcher: VariantFetcher) -> None:
        self.name = name
        self.importer = importer
        self.fetcher = fetcher

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        return self.fetcher(request)

    def import_build(self, request: ImportRequest) -> ImportResult:
        result = self.importer(request)
        if result is None:
            message = f"The {self.name} importer did not produce a result"
            raise RuntimeError(message)
        return result


def open_session(url: str) -> ImportSession:
    return ImportSession(select_source(url))


def select_source(url: str) -> ImportSource:
    host = (urlparse(url.strip()).hostname or "").casefold()
    if host in {"d2core.com", "www.d2core.com"}:
        parse_d2core_url(url)
        return D2CoreImportSource()
    if host == "d4guides.gg":
        return D4GuidesImportSource()
    if host == "maxroll.gg" or host.endswith(".maxroll.gg"):
        return _SelectedSource("maxroll", import_maxroll, fetch_variants_maxroll)
    if host == "d4builds.gg" or host.endswith(".d4builds.gg"):
        return _SelectedSource("d4builds", import_d4builds, fetch_variants_d4builds)
    if host == "infinitybuilds.gg" or host.endswith(".infinitybuilds.gg"):
        return _SelectedSource("infinitybuilds", import_infinitybuilds, fetch_variants_infinitybuilds)
    if host == "mobalytics.gg" or host.endswith(".mobalytics.gg"):
        return _SelectedSource("mobalytics", import_mobalytics, fetch_variants_mobalytics)
    message = f"Unsupported build-guide URL: {url}"
    raise UnsupportedImportSourceError(message)


def import_build(request: ImportRequest, *, session: ImportSession | None = None) -> ImportResult:
    active_session = session or open_session(request.url)
    owns_session = session is None
    try:
        return active_session.import_build(request)
    finally:
        if owns_session:
            active_session.close()
