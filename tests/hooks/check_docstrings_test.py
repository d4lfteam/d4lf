from typing import TYPE_CHECKING

import pytest

from hooks.check_docstrings import check_file

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("source", "location"),
    [
        pytest.param('"""Module docstring."""\n', "1:1", id="module"),
        pytest.param('class Example:\n    """Class docstring."""\n', "2:5", id="class"),
        pytest.param('def example():\n    """Function docstring."""\n', "2:5", id="function"),
        pytest.param('async def example():\n    ""\n', "2:5", id="empty_async_function"),
        pytest.param('def example():\n    if enabled:\n        "Standalone string."\n', "3:9", id="nested"),
        pytest.param('field = 1\n"Attribute docstring."\n', "2:1", id="attribute"),
    ],
)
def test_check_file_reports_standalone_strings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], source: str, location: str
) -> None:
    file = tmp_path / "example.py"
    file.write_text(source, encoding="utf-8")

    assert check_file(file) == 1
    assert (
        capsys.readouterr().out
        == f"{file}:{location}: Docstrings and other standalone string literals are prohibited.\n"
    )


def test_check_file_allows_string_values(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "example.py"
    file.write_text(
        'value = """Assigned\nstring."""\ndef example():\n    return "Returned string."\n', encoding="utf-8"
    )

    assert check_file(file) == 0
    assert capsys.readouterr().out == ""


def test_check_file_reports_invalid_syntax(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "invalid.py"
    file.write_text("value =\n", encoding="utf-8")

    assert check_file(file) == 1
    assert capsys.readouterr().out.startswith(f"{file}: invalid syntax")


def test_check_file_reports_unreadable_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "unreadable.py"

    def deny_read(_path: Path) -> bytes:
        msg = "Permission denied"
        raise PermissionError(msg)

    monkeypatch.setattr(type(file), "read_bytes", deny_read)

    assert check_file(file) == 1
    assert capsys.readouterr().out == f"{file}: Permission denied\n"
