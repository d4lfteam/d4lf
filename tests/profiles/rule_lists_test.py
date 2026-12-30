from PyQt6.QtWidgets import QAbstractItemView, QComboBox, QDialog

from src.game_data import GameCatalog
from src.profiles import TributeFilterModel
from src.profiles.editor import NameDialog
from src.profiles.rule_lists import AspectUpgradesTab, CreateTribute, TributesTab


def _texts(tab: AspectUpgradesTab | TributesTab) -> list[str]:
    items = (tab.list_widget.item(row) for row in range(tab.list_widget.count()))
    return [item.text() for item in items if item is not None]


def test_added_aspect_is_no_longer_offered(qapp, monkeypatch, click) -> None:
    existing, added = GameCatalog().aspect_list[:2]
    aspects = [existing]
    tab = AspectUpgradesTab(aspects)
    tab.load()
    result = QDialog.DialogCode.Rejected

    def exec_dialog(dialog: NameDialog[QComboBox]) -> int:
        assert dialog.name_input.findText(existing) == -1
        assert dialog.name_input.findText(added) >= 0
        dialog.name_input.setCurrentText(added)
        return result

    monkeypatch.setattr(NameDialog, "exec", exec_dialog)
    click(tab, "Add Aspect")
    assert aspects == [existing]
    result = QDialog.DialogCode.Accepted
    click(tab, "Add Aspect")

    assert aspects == _texts(tab) == [existing, added]


def test_remove_selected_removes_every_selected_row_and_warns_without_selection(qapp, warning, click) -> None:
    aspects = GameCatalog().aspect_list[:3]
    middle = aspects[1]
    tab = AspectUpgradesTab(aspects)
    tab.load()
    tab.list_widget.clearSelection()

    click(tab, "Remove Selected")
    assert len(aspects) == 3
    warning.assert_called_once_with(tab, "Warning", "Select at least one rule to remove.")

    assert tab.list_widget.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
    for row in (0, 2):
        item = tab.list_widget.item(row)
        assert item is not None
        item.setSelected(True)
    click(tab, "Remove Selected")

    assert aspects == _texts(tab) == [middle]


def test_tribute_is_added_with_its_label(qapp, monkeypatch, click) -> None:
    key, label = next(iter(GameCatalog().tribute_dict.items()))
    tributes = TributeFilterModel()
    tab = TributesTab(tributes)
    tab.load()

    def exec_dialog(dialog: CreateTribute) -> int:
        dialog.name_input.setCurrentText(label)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(CreateTribute, "exec", exec_dialog)
    click(tab, "Add Tribute")

    assert tributes.name == [key]
    assert _texts(tab) == [f"Tribute: {label}"]
    assert tab.rarity_row.line_edit.text() == "All rarities"


def test_unknown_and_duplicate_tributes_are_rejected(qapp, warning) -> None:
    key, label = next(iter(GameCatalog().tribute_dict.items()))
    dialog = CreateTribute([key])

    for text, message in (
        ("unknown", "Select a valid tribute from the list."),
        (label, "Tribute already exist. You can modify the existing one."),
    ):
        dialog.name_input.setCurrentText(text)
        dialog.accept()
        assert warning.call_args.args[2] == message
        assert dialog.result() == QDialog.DialogCode.Rejected
