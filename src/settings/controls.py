import enum
import subprocess
import sys
from typing import TYPE_CHECKING, cast

from PyQt6.QtCore import QCoreApplication, QSignalBlocker
from PyQt6.QtWidgets import QCheckBox, QLineEdit, QMessageBox, QSpinBox, QWidget

from src.desktop.widgets import CheckmarkCheckBox, IgnoreScrollWheelComboBox
from src.settings import IS_FROZEN, MoveItemsType, get_settings
from src.settings.widgets import QChestTabWidget, QHotkeyWidget, SaveSetting, SegmentedControl

if TYPE_CHECKING:
    from src.settings.types import SettingValue

MAX_SEGMENTED_CONTROL_OPTIONS = 3


def create_control(section: str, key: str, value: SettingValue, is_hotkey: bool, save: SaveSetting) -> QWidget:
    def save_value(new_value: SettingValue) -> bool:
        return save(section, key, new_value)

    if key == "check_chest_tabs":
        # A reload replaces the settings models, so look up the tab count each time.
        return QChestTabWidget(lambda: get_settings().general.max_stash_tabs, cast("list[int]", value), save_value)
    if key == "max_stash_tabs":
        return SegmentedControl({"6": "6", "7": "7"}, value, save_value)
    if key in {"move_to_inv_item_type", "move_to_stash_item_type"}:
        return SegmentedControl({item.title(): item for item in MoveItemsType}, value, save_value, multi=True)
    if is_hotkey:
        return QHotkeyWidget(str(value), save_value)
    if isinstance(value, enum.StrEnum):
        options = [str(option) for option in type(value)]
        if len(options) <= MAX_SEGMENTED_CONTROL_OPTIONS:
            return SegmentedControl({option: option for option in options}, value, save_value)
        combo = IgnoreScrollWheelComboBox()
        combo.addItems(options)
        combo.setCurrentText(value)
        combo.currentTextChanged.connect(save_value)
        return combo
    if isinstance(value, bool):
        checkbox = CheckmarkCheckBox()
        checkbox.setObjectName("switch")
        checkbox.setChecked(value)
        checkbox.stateChanged.connect(lambda: save_value(str(checkbox.isChecked())))
        return checkbox
    if isinstance(value, int):
        spin_box = QSpinBox()
        spin_box.setRange(0, 10000)
        spin_box.setValue(value)
        spin_box.valueChanged.connect(save_value)
        return spin_box
    line_edit = QLineEdit(str(value))
    line_edit.editingFinished.connect(lambda: save_value(line_edit.text()))
    return line_edit


def reset_control(control: QWidget, value: SettingValue) -> None:
    with QSignalBlocker(control):
        _show_value(control, value)


def _show_value(control: QWidget, value: SettingValue) -> None:
    if isinstance(control, QChestTabWidget):
        control.reset_values(cast("list[int]", value))
    elif isinstance(control, SegmentedControl):
        control.reset_values(value)
    elif isinstance(control, IgnoreScrollWheelComboBox):
        control.setCurrentText(str(value))
    elif isinstance(control, QCheckBox):
        control.setChecked(cast("bool", value))
    elif isinstance(control, QSpinBox):
        control.setValue(cast("int", value))
    elif isinstance(control, QLineEdit | QHotkeyWidget):
        control.setText(str(value))


def prompt_restart(parent: QWidget) -> None:
    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Question)
    msg.setWindowTitle("Restart required")
    msg.setText("Vision mode changes require restarting d4lf. Restart now?")
    restart_button = msg.addButton("Restart now", QMessageBox.ButtonRole.AcceptRole)
    msg.addButton("Later", QMessageBox.ButtonRole.RejectRole)
    msg.exec()
    if msg.clickedButton() is not restart_button:
        return
    command = [sys.executable, *sys.argv[1:]] if IS_FROZEN else [sys.executable, *sys.argv]
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    subprocess.Popen(command, creationflags=creationflags)
    if app := QCoreApplication.instance():
        app.quit()
