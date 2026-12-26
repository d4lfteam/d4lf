from typing import override

import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QApplication, QDialog

from src.game_data import SigilRules
from src.profiles import SigilConditionModel, SigilFilterModel
from src.profiles.sigil import CreateSigil, SigilsTab, SigilWidget
from src.profiles.sigil import dialogs as dialog_module


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _first_affix_key() -> str:
    return SigilRules.default().targets("affix")[0].name


def _first_dungeon_key() -> str:
    return SigilRules.default().targets("dungeon")[0].name


def _loaded_tab(name: str) -> SigilsTab:
    model = SigilFilterModel(blacklist=[SigilConditionModel(name=name, condition=[])])
    tab = SigilsTab(model)
    tab.load()
    return tab


def _layout_widgets(layout) -> list[SigilWidget]:
    items = (layout.itemAt(index) for index in range(layout.count()))
    return [item.widget() for item in items if item is not None and isinstance(item.widget(), SigilWidget)]


def _layout_widget(tab: SigilsTab):
    tab.blacklist_container.expand()
    layout_item = tab.blacklist_layout.itemAt(0)
    assert layout_item is not None
    widget = layout_item.widget()
    assert widget is not None
    return widget


def test_global_affix_blacklist_loads_as_affix_kind(qapp, mock_ini_loader) -> None:
    tab = _loaded_tab(_first_affix_key())
    widget = _layout_widget(tab)
    assert isinstance(widget, SigilWidget)
    assert widget.kind == "affix"


def test_dungeon_blacklist_loads_as_dungeon_kind(qapp, mock_ini_loader) -> None:
    tab = _loaded_tab(_first_dungeon_key())
    widget = _layout_widget(tab)
    assert isinstance(widget, SigilWidget)
    assert widget.kind == "dungeon"


def test_sigil_lists_keep_canonical_targets_for_mixed_rule_kinds(qapp, mock_ini_loader) -> None:
    dungeon_name = _first_dungeon_key()
    affix_name = _first_affix_key()
    model = SigilFilterModel(
        blacklist=[SigilConditionModel(name=dungeon_name)], whitelist=[SigilConditionModel(name=affix_name)]
    )

    tab = SigilsTab(model)
    tab.load()

    assert tab.blacklist_layout.count() == tab.whitelist_layout.count() == 0
    tab.blacklist_container.expand()
    tab.whitelist_container.expand()
    assert [widget.sigil.name for widget in _layout_widgets(tab.blacklist_layout)] == [dungeon_name]
    assert [widget.sigil.name for widget in _layout_widgets(tab.whitelist_layout)] == [affix_name]


@pytest.mark.parametrize("expanded", [False, True], ids=["before_expansion", "after_expansion"])
def test_create_sigil_adds_one_widget_for_the_saved_rule(qapp, mocker, expanded: bool) -> None:
    target = SigilRules.default().targets("dungeon")[0]
    model = SigilFilterModel()
    tab = SigilsTab(model)
    tab.load()
    if expanded:
        tab.blacklist_container.expand()

    dialog = mocker.patch("src.profiles.sigil.tab.CreateSigil").return_value
    dialog.exec.return_value = QDialog.DialogCode.Accepted
    dialog.get_value.return_value = (target.display, "blacklist", target.target_type)

    tab.create_sigil()

    assert [rule.name for rule in model.blacklist] == [target.name]
    assert len(_layout_widgets(tab.blacklist_layout)) == int(expanded)

    tab.blacklist_container.expand()

    (widget,) = _layout_widgets(tab.blacklist_layout)
    assert widget.sigil is model.blacklist[0]


def test_remove_sigil_removes_the_selected_canonical_rule(qapp, monkeypatch) -> None:
    name = _first_dungeon_key()
    model = SigilFilterModel(blacklist=[SigilConditionModel(name=name)])
    tab = SigilsTab(model)
    tab.load()

    class _AcceptedRemoveDialog(QDialog):
        def __init__(self, *_args, **_kwargs) -> None:
            super().__init__()

        @override
        def exec(self) -> int:
            return QDialog.DialogCode.Accepted

        def get_value(self) -> list[str]:
            return [name]

    monkeypatch.setattr("src.profiles.sigil.tab.SelectToDeleteDialog", _AcceptedRemoveDialog)
    tab.remove_sigil(blacklist=True)

    assert model.blacklist == []
    assert _layout_widgets(tab.blacklist_layout) == []


def test_duplicate_sigil_rename_reverts_without_losing_canonical_identity(qapp, mocker) -> None:
    names = [target.name for target in SigilRules.default().targets("dungeon")[:3]]
    model = SigilFilterModel(blacklist=[SigilConditionModel(name=name) for name in names[:2]])
    tab = SigilsTab(model)
    tab.load()
    widget = _layout_widget(tab)
    warning = mocker.patch("src.profiles.sigil.tab.QMessageBox.warning")

    duplicate_index = widget.sigil_name_combo.findText(SigilRules.default().target(names[1]).display)
    widget.sigil_name_combo.setCurrentIndex(duplicate_index)
    assert warning.called
    assert [condition.name for condition in model.blacklist] == names[:2]

    warning.reset_mock()
    replacement_index = widget.sigil_name_combo.findText(SigilRules.default().target(names[2]).display)
    widget.sigil_name_combo.setCurrentIndex(replacement_index)

    assert not warning.called
    assert [condition.name for condition in model.blacklist] == [names[2], names[1]]


def test_affix_kind_has_condition_list(qapp, mock_ini_loader) -> None:
    tab = _loaded_tab(_first_affix_key())
    widget = _layout_widget(tab)
    assert hasattr(widget, "condition_list")


def test_dungeon_kind_has_condition_list(qapp, mock_ini_loader) -> None:
    tab = _loaded_tab(_first_dungeon_key())
    widget = _layout_widget(tab)
    assert hasattr(widget, "condition_list")


def test_create_sigil_remembers_size(qapp, monkeypatch) -> None:
    store: dict[str, QSize] = {}

    class FakeSettings:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def value(self, key, default=None):
            return store.get(key, default)

        def setValue(self, key, value) -> None:  # ruff:ignore[N802]
            store[key] = value

    monkeypatch.setattr(dialog_module, "QSettings", FakeSettings)

    dialog = CreateSigil([], [])
    dialog.resize(640, 360)
    dialog.closeEvent(QCloseEvent())

    restored = CreateSigil([], [])
    assert restored.size() == QSize(640, 360)


def test_create_sigil_detects_duplicate_canonical_target(qapp, mocker) -> None:
    name = _first_dungeon_key()
    display = SigilRules.default().target(name, target_type="dungeon").display
    dialog = CreateSigil([name], [])
    dialog.name_input.setCurrentText(display)
    mock_warning = mocker.patch("src.profiles.sigil.dialogs.QMessageBox.warning")

    dialog.accept()

    assert mock_warning.called
    assert dialog.result() == QDialog.DialogCode.Rejected
