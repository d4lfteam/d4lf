from typing import TYPE_CHECKING

from src.settings import GeneralModel, MoveItemsType
from src.settings.widgets import QChestTabWidget, SegmentedControl

if TYPE_CHECKING:
    from pydantic import BaseModel

    from src.settings.types import SettingValue


def test_chest_tab_widget_saves_checked_tabs(qapp) -> None:
    saved: list[tuple[str, str, SettingValue]] = []

    def save(_model: BaseModel, section: str, key: str, value: SettingValue) -> bool:
        saved.append((section, key, value))
        return True

    model = GeneralModel(max_stash_tabs=6)
    widget = QChestTabWidget(model, "general", "check_chest_tabs", [0], save)
    assert len(widget.all_checkboxes) == 6

    widget.all_checkboxes[2].setChecked(True)

    assert saved == [("general", "check_chest_tabs", "1,3")]

    widget.reset_values([1])
    assert [box.isChecked() for box in widget.all_checkboxes[:3]] == [False, True, False]


def test_segmented_control_saves_single_selection(qapp) -> None:
    saved: list[str] = []
    control = SegmentedControl({"6": "6", "7": "7"}, 7, saved.append)
    assert control.buttons["7"].isChecked()

    control.buttons["6"].click()
    control.reset_values("7")

    assert saved == ["6"]
    assert [button.isChecked() for button in control.buttons.values()] == [False, True]


def test_multi_segmented_control_saves_all_checked_values(qapp) -> None:
    saved: list[str] = []
    options = {item.title(): item for item in MoveItemsType}
    control = SegmentedControl(options, [MoveItemsType.junk], saved.append, multi=True)

    control.buttons["Favorites"].click()
    control.buttons["Junk"].click()
    control.reset_values([MoveItemsType.unmarked])

    assert saved == ["favorites,junk", "favorites"]
    assert [button.isChecked() for button in control.buttons.values()] == [False, False, True]
