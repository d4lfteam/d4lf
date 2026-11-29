import importlib

import pytest
from PyQt6.QtWidgets import QApplication, QDialog

from src.game_data import SigilRules
from src.profiles.sigil.dialogs import CreateSigil


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_dialogs_module_is_importable() -> None:
    module = importlib.import_module("src.profiles.sigil.dialogs")
    assert hasattr(module, "CreateSigil")


@pytest.mark.parametrize("list_type", ["whitelist", "blacklist"])
def test_create_sigil_duplicate_warning_names_the_target_list(qapp, mocker, list_type) -> None:
    target = SigilRules.default().targets("dungeon")[0]
    existing = [target.name]
    dialog = CreateSigil(existing if list_type == "whitelist" else [], existing if list_type == "blacklist" else [])
    dialog.name_input.setCurrentText(target.display)
    dialog.type_input.setCurrentText(list_type)
    warning = mocker.patch("src.profiles.sigil.dialogs.QMessageBox.warning")

    dialog.accept()

    warning.assert_called_once_with(
        dialog, "Warning", f"Sigil already exist in {list_type}. You can modify the existing one."
    )
    assert dialog.result() == QDialog.DialogCode.Rejected
