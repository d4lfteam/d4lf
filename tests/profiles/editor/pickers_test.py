from src.profiles.editor import SelectToDeleteDialog


def test_select_to_delete_dialog_returns_checked_values(qapp) -> None:
    dialog = SelectToDeleteDialog("Delete Things", "Things", "Select:", [("a", 10), ("b", 20), ("c", 30)])

    dialog.checkboxes[10].setChecked(True)
    dialog.checkboxes[30].setChecked(True)

    assert dialog.windowTitle() == "Delete Things"
    assert dialog.get_value() == [10, 30]
