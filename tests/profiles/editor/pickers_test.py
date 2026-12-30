from PyQt6.QtWidgets import QDialog, QWidget

from src.game_data import ItemRarity
from src.profiles.editor import rarity_row, select_to_delete
from src.profiles.editor.pickers import CheckboxListDialog


def test_select_to_delete_returns_checked_values(qapp, monkeypatch) -> None:
    result = QDialog.DialogCode.Accepted

    def exec_dialog(dialog: CheckboxListDialog[int]) -> int:
        assert dialog.windowTitle() == "Delete Things"
        dialog.checkboxes[10].setChecked(True)
        dialog.checkboxes[30].setChecked(True)
        return result

    monkeypatch.setattr(CheckboxListDialog, "exec", exec_dialog)
    entries = [("a", 10), ("b", 20), ("c", 30)]

    assert select_to_delete(None, "Delete Things", "Things", "Select:", entries) == [10, 30]
    result = QDialog.DialogCode.Rejected
    assert select_to_delete(None, "Delete Things", "Things", "Select:", entries) == []


def test_picker_row_updates_list_and_summary_only_when_accepted(qapp, monkeypatch, click) -> None:
    rarities = [ItemRarity.Common]
    parent = QWidget()
    row = rarity_row(parent, rarities)
    parent.setLayout(row)
    result = QDialog.DialogCode.Accepted

    def exec_dialog(dialog: CheckboxListDialog[ItemRarity]) -> int:
        assert dialog.get_selected() == rarities
        click(dialog, "Clear")
        dialog.checkboxes[ItemRarity.Rare].setChecked(True)
        return result

    monkeypatch.setattr(CheckboxListDialog, "exec", exec_dialog)
    assert row.line_edit.text() == "common"
    click(parent, "...")
    assert rarities == [ItemRarity.Rare]
    assert row.line_edit.text() == "rare"

    rarities[:] = []
    result = QDialog.DialogCode.Rejected
    click(parent, "...")
    assert rarities == []
    assert rarity_row(parent, rarities).line_edit.text() == "All rarities"
