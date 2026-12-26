import runpy

import pytest


def test_missing_checkout_reports_path_without_generating(tmp_path, monkeypatch, capsys, mocker) -> None:
    missing = tmp_path / "missing"
    monkeypatch.setattr("sys.argv", ["generate", str(missing)])
    generate = mocker.patch("src.tools.data_generation.datasets.main")
    with pytest.raises(SystemExit):
        runpy.run_module("src.tools.data_generation", run_name="__main__")

    assert str(missing) in capsys.readouterr().out
    generate.assert_not_called()
