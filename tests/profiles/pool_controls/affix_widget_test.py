import operator

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QApplication, QWidget

from src.profiles import AffixFilterModel, CharmFilterModel, SealFilterModel
from src.profiles.pool_controls import AffixWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class MockGroupEditor(QWidget):
    def __init__(self, config) -> None:
        super().__init__()
        self.config = config

    def refresh_greater_count(self) -> None:
        pass


def test_affix_widget_parent_config(qapp, mock_ini_loader) -> None:
    seal_config = SealFilterModel(affix_pool=[])
    charm_config = CharmFilterModel(affix_pool=[])

    affix = AffixFilterModel(name="movement_speed", value=None)

    parent_seal = MockGroupEditor(seal_config)
    widget_seal = AffixWidget(affix, parent=parent_seal)
    assert widget_seal.is_seal

    parent_charm = MockGroupEditor(charm_config)
    widget_charm = AffixWidget(affix, parent=parent_charm)
    assert not widget_charm.is_seal


def test_affix_widget_clears_on_empty_filter(qapp, mock_ini_loader) -> None:
    affix = AffixFilterModel(name="adept_action_damage_reduction_while_moving", value=None)
    seal_config = SealFilterModel(affix_pool=[])

    parent = MockGroupEditor(seal_config)
    widget = AffixWidget(affix, parent=parent)

    assert widget.affix.name == "adept_action_damage_reduction_while_moving"

    widget.filtered_affixes = {}
    widget.name_combo.clear()

    widget.update_name("")

    assert operator.not_(widget.affix.name)


def test_shared_choices_keep_selections_independent(qapp, mock_ini_loader) -> None:
    a, b = (AffixWidget(AffixFilterModel(name="movement_speed", value=None)) for _ in range(2))
    assert a.name_combo.model() is b.name_combo.model()
    a.name_combo.setEditText(a.get_affix_dict()["maximum_life"])
    assert a.affix.name == "maximum_life"
    assert b.affix.name == "movement_speed"
    a.name_combo.setEditText("invalid")
    assert a.affix.name == ""
    assert b.name_combo.currentText() == b.get_affix_dict()["movement_speed"]


def test_affix_choices_rebuild_after_qt_disposes_model(qapp, mock_ini_loader, monkeypatch) -> None:
    monkeypatch.setattr(AffixWidget, "_choices", {})
    first = AffixWidget(AffixFilterModel(name="movement_speed", value=None))
    model = first.name_combo.model()
    assert model is not None
    sip.delete(first)
    sip.delete(model)
    second = AffixWidget(AffixFilterModel(name="movement_speed", value=None))
    assert second.name_combo.currentText() == second.get_affix_dict()["movement_speed"]
