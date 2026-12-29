from PyQt6 import sip

from src.game_data import GameCatalog
from src.profiles import AffixFilterModel
from src.profiles.pool_controls import AffixWidget
from src.profiles.pool_controls.affix_widget import _affixes_for_set


def _widget(name: str = "movement_speed") -> AffixWidget:
    return AffixWidget(AffixFilterModel(name=name))


def test_affixes_for_set_uses_longest_set_prefix_and_strips_its_label() -> None:
    affixes = {
        "fury_damage": "fury Damage",
        "fury_of_the_storm_damage": "fury of the storm Damage",
        "movement_speed": "Movement Speed",
    }
    sets = {"fury", "fury_of_the_storm"}

    assert _affixes_for_set(affixes, sets, "fury") == {"fury_damage": "Damage"}
    assert _affixes_for_set(affixes, sets, "fury_of_the_storm") == {"fury_of_the_storm_damage": "Damage"}
    assert _affixes_for_set(affixes, sets, None) == {"movement_speed": "Movement Speed"}


def test_seal_affixes_are_grouped_by_set(qapp) -> None:
    name = "applied_alchemy_physical_damage"
    widget = AffixWidget(AffixFilterModel(name=name), "seal")
    selected_set = widget.set_combo.currentText()
    assert selected_set == "applied_alchemy"
    assert widget.name_combo.currentText() == "physical damage"
    assert widget.affix.name == name

    widget.set_combo.setCurrentIndex(0)

    assert widget.affix.name in GameCatalog().seal_affix_dict
    assert not widget.affix.name.startswith(selected_set)
    widget.name_combo.setEditText("invalid")
    assert widget.affix.name == ""


def test_only_seals_have_a_set_selector(qapp) -> None:
    assert not hasattr(AffixWidget(AffixFilterModel(name="movement_speed"), "charm"), "set_combo")


def test_shared_choices_keep_selections_independent(qapp) -> None:
    labels = GameCatalog().affix_dict
    a, b = _widget(), _widget()
    assert a.name_combo.model() is b.name_combo.model()
    a.name_combo.setEditText(labels["maximum_life"])
    assert a.affix.name == "maximum_life"
    assert b.affix.name == "movement_speed"
    a.name_combo.setEditText("invalid")
    assert a.affix.name == ""
    assert b.name_combo.currentText() == labels["movement_speed"]


def test_affix_choices_rebuild_after_qt_disposes_model(qapp, monkeypatch) -> None:
    monkeypatch.setattr(AffixWidget, "_choices", {})
    first = _widget()
    model = first.name_combo.model()
    assert model is not None
    sip.delete(first)
    sip.delete(model)
    assert _widget().name_combo.currentText() == GameCatalog().affix_dict["movement_speed"]
