import typing

import pytest

from src.loot.colors import FILTER_COLORS_COLORBLIND, FILTER_COLORS_DEFAULT, get_filter_colors, visible_missing_affixes
from src.settings import get_settings

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.mark.parametrize(
    ("limit", "expected"), [(0, []), (2, ["maximum_life", "armor"]), (5, ["maximum_life", "armor", "dexterity"])]
)
def test_visible_missing_affixes_keeps_profile_order_up_to_the_limit(
    limit: int, expected: list[str], mocker: MockerFixture
) -> None:
    mocker.patch.object(get_settings().advanced_options, "max_missing_affixes_shown", limit)

    assert visible_missing_affixes(["maximum_life", "armor", "dexterity"]) == expected


def test_colorblind_setting_switches_palette(mocker: MockerFixture) -> None:
    general = get_settings().general
    mocker.patch.object(general, "colorblind_mode", True)
    assert get_filter_colors() == FILTER_COLORS_COLORBLIND
    general.colorblind_mode = False
    assert get_filter_colors() == FILTER_COLORS_DEFAULT
