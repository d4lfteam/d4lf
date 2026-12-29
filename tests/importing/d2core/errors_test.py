from src.importing import ImportSourceError
from src.importing.d2core.errors import INVALID_URL, D2CoreImportError


def test_import_error_formats_its_code() -> None:
    error = D2CoreImportError(INVALID_URL, "The planner URL was invalid")

    assert isinstance(error, ImportSourceError)
    assert str(error) == "D2C-E101: The planner URL was invalid"
    assert (error.code, error.detail) == ("D2C-E101", "The planner URL was invalid")
