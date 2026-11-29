import pytest
from PyQt6.QtWidgets import QApplication

from src.game_data import GameCatalog
from src.profiles import AffixFilterModel
from src.profiles.pool_controls.threshold import ThresholdWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_threshold_widget_starts_in_percent_mode_for_percent_filters(qapp, mock_ini_loader) -> None:
    model = AffixFilterModel(name=next(iter(GameCatalog().affix_dict)), min_percent_of_affix=40)
    widget = ThresholdWidget(model)

    assert widget.mode_combo.currentText() == "Min %"
    assert widget.value_edit.text() == "40"


def test_threshold_widget_rejects_out_of_range_percent(qapp, mock_ini_loader, mocker) -> None:
    warning = mocker.patch("src.profiles.pool_controls.threshold.QMessageBox.warning")
    model = AffixFilterModel(name=next(iter(GameCatalog().affix_dict)), min_percent_of_affix=40)
    widget = ThresholdWidget(model)

    widget.update_value("150")

    warning.assert_called_once()
    assert model.min_percent_of_affix == 40
    assert widget.value_edit.text() == "40"


def test_set_min_percent_converts_value_mode(qapp, mock_ini_loader) -> None:
    model = AffixFilterModel(name=next(iter(GameCatalog().affix_dict)), value=3.0)
    widget = ThresholdWidget(model)

    widget.set_min_percent(55, convert_mode=True)

    assert model.min_percent_of_affix == 55
    assert model.value is None
