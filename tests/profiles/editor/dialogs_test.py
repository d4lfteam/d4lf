import pytest
from PyQt6.QtWidgets import QDialog, QSpinBox, QWidget

from src.profiles.editor import NameDialog, NewNameDialog, ask_number


@pytest.mark.parametrize(("button", "expected"), [("OK", 40), ("Cancel", None)])
def test_ask_number_returns_the_value_only_when_accepted(qapp, monkeypatch, click, button, expected) -> None:
    def exec_dialog(dialog: NameDialog[QSpinBox]) -> int:
        assert dialog.windowTitle() == "Set Min Power"
        assert dialog.name_input.value() == 70
        dialog.name_input.setValue(40)
        click(dialog, button)
        return dialog.result()

    monkeypatch.setattr(NameDialog, "exec", exec_dialog)

    assert ask_number(QWidget(), "Min Power", 100, default=70) == expected


@pytest.mark.parametrize(("name", "message"), [("", "empty"), ("sword", "duplicate"), ("amulet", None)])
def test_new_names_must_be_unique_and_not_empty(qapp, warning, name, message) -> None:
    parent = QWidget()
    dialog = NewNameDialog("Item", ["sword"], ("empty", "duplicate"), parent)
    dialog.name_input.setText(name)

    dialog.accept()

    assert (dialog.result() == QDialog.DialogCode.Accepted) is (message is None)
    assert [call.args[2] for call in warning.call_args_list] == ([] if message is None else [message])
