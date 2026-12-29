import pytest

from src.profiles import AffixFilterModel, AspectUniqueFilterModel
from src.profiles.pool_controls.threshold import ThresholdWidget


def test_out_of_range_percent_is_rejected(qapp, warning) -> None:
    model = AffixFilterModel(name="movement_speed", min_percent_of_affix=40)
    widget = ThresholdWidget(model)
    assert (widget.mode_combo.currentText(), widget.value_edit.text()) == ("Min %", "40")

    widget.value_edit.setText("150")

    assert warning.call_args.args[2] == "Min % must be between 0 and 100."
    assert (model.min_percent_of_affix, widget.value_edit.text()) == (40, "40")


def test_convert_to_min_percent_replaces_value(qapp) -> None:
    model = AffixFilterModel(name="movement_speed", value=3.0)
    ThresholdWidget(model).convert_to_min_percent(55)
    assert (model.min_percent_of_affix, model.value) == (55, None)


def test_value_and_percent_are_mutually_exclusive(qapp) -> None:
    model = AspectUniqueFilterModel(name="ancients_oath", value=1.5)
    widget = ThresholdWidget(model)

    widget.mode_combo.setCurrentText("Min %")
    widget.value_edit.setText("25")
    assert (model.min_percent_of_aspect, model.value) == (25, None)

    widget.mode_combo.setCurrentText("Value")
    widget.value_edit.setText("2.5")
    assert model.value == pytest.approx(2.5)
    assert model.min_percent_of_aspect == 0
    widget.value_edit.setText("-")
    assert model.value == pytest.approx(2.5)
    widget.value_edit.setText("")
    assert model.value is None
