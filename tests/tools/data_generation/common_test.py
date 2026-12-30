import json

import pytest

from src.tools.data_generation import common
from src.tools.data_generation.common import clean_item_name, item_name, write_catalog


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Harlequin’s Crest, ", "harlequins_crest"),  # ruff:ignore[RUF001]
        ("[ms]Gros{d}[fs]Grosse", "gros"),
        ("[p]Boots", "boots"),
    ],
)
def test_clean_item_name_removes_punctuation_and_grammar_markers(name, expected) -> None:
    assert clean_item_name(name) == expected


def test_item_name_warns_about_missing_strings(d4data, capsys) -> None:
    d4data.strings("Item_Unnamed", Flavor="text")

    assert item_name(d4data.root, "Item_Unnamed") is None
    assert capsys.readouterr().out == ""
    assert item_name(d4data.root, "Item_Missing") is None
    assert "Could not find file named" in capsys.readouterr().out


def test_write_catalog_formats_sorted_unescaped_with_trailing_newline(d4data) -> None:
    write_catalog("test", {"b": "é", "a": [1]})

    assert (d4data.output / "test.json").read_text(encoding="utf-8") == (
        '{\n    "a": [\n        1\n    ],\n    "b": "é"\n}\n'
    )


def test_write_catalog_merges_custom_data_and_reports_redundant_entries(d4data, tmp_path, monkeypatch, capsys) -> None:
    custom = {
        "sets": ["existing", "added"],
        "sigils": {"minor": {"new": "New", "same": "Same", "changed": "After"}, "major": {"boss": "Boss"}},
    }
    monkeypatch.setattr(common, "CUSTOM_DATA", tmp_path / "custom.json")
    common.CUSTOM_DATA.write_text(json.dumps(custom), encoding="utf-8")

    write_catalog("sets", ["existing"])
    write_catalog("sigils", {"minor": {"existing": "Existing", "same": "Same", "changed": "Before"}})

    assert d4data.generated("sets") == ["added", "existing"]
    assert d4data.generated("sigils") == {
        "minor": {"existing": "Existing", "new": "New", "same": "Same", "changed": "After"},
        "major": {"boss": "Boss"},
    }
    assert capsys.readouterr().out.splitlines() == [
        "sets: 'existing' already exists. Can be deleted from custom json",
        "sigils.minor: 'same' already exists. Can be deleted from custom json",
        "sigils.minor: 'changed' already exists but with different value",
    ]
