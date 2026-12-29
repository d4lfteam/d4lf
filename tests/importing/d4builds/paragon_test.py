from typing import cast

import pytest
from selenium.common.exceptions import TimeoutException

from src.importing.d4builds.paragon import extract_d4builds_paragon_steps


def _driver(mocker, board):
    driver = mocker.Mock()
    driver.find_elements.side_effect = lambda _by, class_name: {"paragon__board": [board]}[class_name]
    return driver


def _board(mocker, rotation: int = 0, glyph: str | None = None):
    board = mocker.Mock()
    board.find_element.return_value.get_attribute.return_value = f"2\nEldritch Bounty \n({glyph})\nStr 64"
    children = {
        "paragon__board__name__glyph": [] if glyph is None else [f"({glyph})"],
        "paragon__board__tile": ["paragon__board__tile r2 c10 active enabled", "paragon__board__tile r3 c10 enabled"],
    }
    board.find_elements.side_effect = lambda _by, class_name: [
        mocker.Mock(get_attribute=lambda _name, value=value: value) for value in children[class_name]
    ]
    board.get_attribute.return_value = f"top: 0px; transform: rotate({rotation}deg);"
    return board


@pytest.mark.parametrize(("rotation", "expected_index"), [(0, 30), (90, 208), (180, 410), (270, 232)])
def test_extract_paragon_steps_rotates_active_tiles(mocker, rotation: int, expected_index: int) -> None:
    [[board]] = extract_d4builds_paragon_steps(_driver(mocker, _board(mocker, rotation, "Tracker")), "Rogue")

    assert board["Name"] == "rogue-eldritch-bounty"
    assert board["Glyph"] == "rogue-tracker"
    assert board["Rotation"] == f"{rotation}°"
    assert [index for index, active in enumerate(cast("list[bool]", board["Nodes"])) if active] == [expected_index]


def test_extract_paragon_steps_keeps_missing_glyph_and_unsupported_rotation(mocker) -> None:
    [[board]] = extract_d4builds_paragon_steps(_driver(mocker, _board(mocker, 45)), "Rogue")

    assert board["Glyph"] == ""
    assert board["Rotation"] == "?°"


def test_extract_paragon_steps_opens_paragon_tab(mocker) -> None:
    mocker.patch("src.importing.d4builds.paragon.time.sleep")
    links = [mocker.Mock() for _ in range(6)]
    driver = mocker.Mock()
    clicked = driver.execute_script
    driver.find_elements.side_effect = lambda _by, class_name: {
        "builder__navigation__link": links,
        "paragon__board": [_board(mocker)] if clicked.called else [],
    }[class_name]

    assert len(extract_d4builds_paragon_steps(driver, "Rogue")[0]) == 1
    clicked.assert_called_once_with("arguments[0].click();", links[2])


def test_extract_paragon_steps_returns_nothing_without_navigation(mocker) -> None:
    mocker.patch("src.importing.d4builds.paragon.WebDriverWait").return_value.until.side_effect = TimeoutException

    assert extract_d4builds_paragon_steps(mocker.Mock(find_elements=lambda *_: []), "Rogue") == []
