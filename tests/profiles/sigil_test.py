import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QComboBox, QDialog

from src.game_data import SigilRules
from src.profiles import SigilConditionModel, SigilFilterModel, SigilPriority, sigil
from src.profiles.sigil import CreateSigil, SigilList, SigilsTab, SigilWidget

RULES = SigilRules.default()
DUNGEONS = RULES.targets("dungeon")
AFFIXES = RULES.targets("affix")


def _tab(**rules: list[str] | str) -> SigilsTab:
    tab = SigilsTab(SigilFilterModel.model_validate(rules))
    tab.load()
    return tab


def _widgets(tab: SigilsTab, list_name: SigilList) -> list[SigilWidget]:
    return tab.containers[list_name].content_widget.findChildren(SigilWidget)


def test_rules_load_with_their_kind_on_first_expansion(qapp) -> None:
    tab = _tab(blacklist=[DUNGEONS[0].name], whitelist=[AFFIXES[0].name])

    for list_name, target in (("blacklist", DUNGEONS[0]), ("whitelist", AFFIXES[0])):
        assert _widgets(tab, list_name) == []
        tab.containers[list_name].expand()
        (widget,) = _widgets(tab, list_name)
        assert (widget.sigil.name, widget.kind, widget.title) == (target.name, target.target_type, target.display)


@pytest.mark.parametrize("expanded", [False, True], ids=["before_expansion", "after_expansion"])
@pytest.mark.parametrize("list_name", ["whitelist", "blacklist"])
def test_created_sigil_gets_one_widget_for_the_saved_rule(qapp, monkeypatch, click, expanded, list_name) -> None:
    target = DUNGEONS[0]
    tab = _tab()
    if expanded:
        tab.containers[list_name].expand()

    def exec_dialog(dialog: CreateSigil) -> int:
        dialog.name_input.setCurrentText(target.display)
        dialog.type_input.setCurrentText(list_name)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(CreateSigil, "exec", exec_dialog)
    click(tab, "Add Sigil")

    (rule,) = getattr(tab.sigil_model, list_name)
    assert rule.name == target.name
    assert len(_widgets(tab, list_name)) == int(expanded)
    tab.containers[list_name].expand()
    (widget,) = _widgets(tab, list_name)
    assert widget.sigil is rule


def test_cancelled_and_unknown_list_types_create_nothing(qapp, monkeypatch) -> None:
    tab = _tab()
    monkeypatch.setattr(CreateSigil, "exec", lambda _self: QDialog.DialogCode.Rejected)
    tab.create_sigil()

    def exec_dialog(dialog: CreateSigil) -> int:
        dialog.type_input.setCurrentText("neither")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(CreateSigil, "exec", exec_dialog)
    tab.create_sigil()

    assert tab.sigil_model == SigilFilterModel()


@pytest.mark.parametrize("list_name", ["whitelist", "blacklist"])
def test_remove_sigil_removes_only_the_selected_rule(qapp, monkeypatch, click, list_name) -> None:
    removed, kept = DUNGEONS[0], AFFIXES[0]
    tab = _tab(**{list_name: [removed.name, kept.name]})
    tab.containers[list_name].expand()
    monkeypatch.setattr(sigil, "select_to_delete", lambda *_args: [removed.name])

    click(tab, f"Remove {list_name.title()} Sigil")

    assert [rule.name for rule in getattr(tab.sigil_model, list_name)] == [kept.name]
    assert [widget.sigil.name for widget in _widgets(tab, list_name)] == [kept.name]


def test_duplicate_rename_reverts_and_a_later_rename_works(qapp, warning) -> None:
    first, second, third = DUNGEONS[:3]
    tab = _tab(blacklist=[first.name, second.name])
    tab.containers["blacklist"].expand()
    widget = _widgets(tab, "blacklist")[0]

    widget.name_combo.setCurrentIndex(widget.name_combo.findText(second.display))
    warning.assert_called_once()
    assert (widget.title, widget.name_combo.currentText()) == (first.display, first.display)
    assert [rule.name for rule in tab.sigil_model.blacklist] == [first.name, second.name]

    warning.reset_mock()
    widget.name_combo.setCurrentIndex(widget.name_combo.findText(third.display))
    assert not warning.called
    assert widget.title == third.display
    assert [rule.name for rule in tab.sigil_model.blacklist] == [third.name, second.name]


def test_priority_selection_updates_model(qapp) -> None:
    tab = _tab()
    tab.priority_combobox.setCurrentIndex(tab.priority_combobox.findText("whitelist"))
    assert tab.sigil_model.priority is SigilPriority.whitelist


def test_conditions_are_added_replaced_in_order_and_removed(qapp, click) -> None:
    first, second, replacement = AFFIXES[1:4]
    rule = SigilConditionModel(name=DUNGEONS[0].name, condition=[first.name, second.name])
    widget = SigilWidget(rule)
    row = widget.condition_list.itemWidget(widget.condition_list.item(0))
    assert row is not None
    combo = row.findChild(QComboBox)
    assert combo is not None
    assert combo.currentText() == first.display

    combo.setCurrentIndex(combo.findText(replacement.display))
    click(widget, "Add Condition")
    assert rule.condition == [replacement.name, second.name, AFFIXES[0].name]

    widget.condition_list.setCurrentRow(1)
    click(widget, "Remove Condition")
    assert rule.condition == [replacement.name, AFFIXES[0].name]


@pytest.mark.parametrize("list_name", ["whitelist", "blacklist"])
@pytest.mark.parametrize("target", [DUNGEONS[0], AFFIXES[0]], ids=["dungeon", "affix"])
def test_duplicate_sigil_warning_names_the_target_list(qapp, warning, list_name, target) -> None:
    dialog = CreateSigil(SigilFilterModel.model_validate({list_name: [target.name]}))
    dialog.kind_input.setCurrentText(target.target_type)
    dialog.name_input.setCurrentText(target.display)
    dialog.type_input.setCurrentText(list_name)

    dialog.accept()

    warning.assert_called_once_with(
        dialog, "Warning", f"Sigil already exist in {list_name}. You can modify the existing one."
    )
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_create_sigil_remembers_size(qapp) -> None:
    dialog = CreateSigil(SigilFilterModel())
    dialog.resize(640, 360)
    dialog.closeEvent(QCloseEvent())

    assert CreateSigil(SigilFilterModel()).size() == QSize(640, 360)
