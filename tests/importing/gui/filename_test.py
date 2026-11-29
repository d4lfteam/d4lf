import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from src.importing.contracts import DEFAULT_FILENAME_PARTS, FilenamePart
from src.importing.gui.filename import FilenameControls


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_filename_part_selector_defaults_to_all_parts(qapp, tmp_path) -> None:
    settings = QSettings(str(tmp_path / "importer.ini"), QSettings.Format.IniFormat)
    parent = QWidget()
    controls = FilenameControls(QVBoxLayout(parent), settings, lambda: None)

    assert controls.selected_parts() == DEFAULT_FILENAME_PARTS
    assert controls.summary_label.text() == "Default file name: Source_Season_Class_Build title_Variant.yaml"


def test_filename_part_selection_persists(qapp, tmp_path) -> None:
    path = str(tmp_path / "importer.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    parent = QWidget()
    controls = FilenameControls(QVBoxLayout(parent), settings, lambda: None)
    controls.part_actions[FilenamePart.CLASS].setChecked(False)
    settings.sync()

    restored_settings = QSettings(path, QSettings.Format.IniFormat)
    restored_parent = QWidget()
    restored = FilenameControls(QVBoxLayout(restored_parent), restored_settings, lambda: None)

    assert FilenamePart.CLASS not in restored.selected_parts()
    assert restored.summary_label.text() == "Default file name: Source_Season_Build title_Variant.yaml"
