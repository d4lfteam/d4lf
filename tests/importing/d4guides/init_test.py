from src.importing import ImportSourceError
from src.importing.d4guides import D4GuidesError, D4GuidesImportSource
from src.importing.d4guides import __all__ as d4guides_exports


def test_d4guides_facade_exports_source_and_error() -> None:
    assert D4GuidesImportSource.name == "d4guides"
    assert issubclass(D4GuidesError, ImportSourceError)
    assert d4guides_exports == ["D4GuidesError", "D4GuidesImportSource"]
