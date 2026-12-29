from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlparse

lazy from src.importing.d2core import D2CoreImportSource, parse_d2core_url
lazy from src.importing.d4builds import fetch_variants_d4builds, import_d4builds
lazy from src.importing.d4guides import D4GuidesImportSource
lazy from src.importing.infinitybuilds import fetch_variants_infinitybuilds, import_infinitybuilds
lazy from src.importing.maxroll import fetch_variants_maxroll, import_maxroll
lazy from src.importing.mobalytics import fetch_variants_mobalytics, import_mobalytics

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.importing.contracts import ImportRequest, ImportResult, VariantMetadata


class UnsupportedImportSourceError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ImportSession:
    name: str
    fetch_variants: Callable[[ImportRequest], list[VariantMetadata]]
    importer: Callable[[ImportRequest], ImportResult | None]
    close: Callable[[], None] = lambda: None

    def import_build(self, request: ImportRequest) -> ImportResult:
        result = self.importer(request)
        if result is None:
            message = f"The {self.name} importer did not produce a result"
            raise RuntimeError(message)
        return result


def open_session(url: str) -> ImportSession:
    host = (urlparse(url.strip()).hostname or "").casefold()
    if host in {"d2core.com", "www.d2core.com"}:
        parse_d2core_url(url)
        d2core = D2CoreImportSource()
        return ImportSession("d2core", d2core.fetch_variants, d2core.import_build, d2core.close)
    if host == "d4guides.gg":
        d4guides = D4GuidesImportSource()
        return ImportSession("d4guides", d4guides.fetch_variants, d4guides.import_build)
    match ".".join(host.split(".")[-2:]):
        case "maxroll.gg":
            return ImportSession("maxroll", fetch_variants_maxroll, import_maxroll)
        case "d4builds.gg":
            return ImportSession("d4builds", fetch_variants_d4builds, import_d4builds)
        case "infinitybuilds.gg":
            return ImportSession("infinitybuilds", fetch_variants_infinitybuilds, import_infinitybuilds)
        case "mobalytics.gg":
            return ImportSession("mobalytics", fetch_variants_mobalytics, import_mobalytics)
        case _:
            message = f"Unsupported build-guide URL: {url}"
            raise UnsupportedImportSourceError(message)
