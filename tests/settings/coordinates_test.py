import pytest

from src.settings import get_ui_coordinates


@pytest.mark.parametrize(
    ("width", "height", "left", "right"),
    [
        (1920, 1080, 0, 1920),
        (1920, 540, 150, 1770),
        (2560, 1080, 0, 2560),
        (2560, 1440, 0, 2560),
        (2560, 1600, 0, 2560),
        (2560, 720, 200, 2360),
        (3440, 1440, 0, 3440),
        (3840, 1080, 300, 3540),
        (3840, 1600, 0, 3840),
        (3840, 2160, 0, 3840),
        (5120, 1440, 400, 4720),
    ],
)
def test_menus_scale_with_the_height_and_follow_the_edges_of_the_playable_area(width, height, left, right) -> None:
    ui = get_ui_coordinates()
    ui.set_resolution((width, height))
    scale = height / 2160
    assert ui.resolution == (width, height)
    assert ui.right_edge == right
    assert ui.tooltip_width == int(780 * scale)
    assert ui.regions["rel_fav_flag"] == tuple(int(value * scale) for value in (8, 6, 16, 20))

    stash_x, *stash = ui.regions["slots_5x10"]
    assert stash_x == int(left + 92 * scale)
    assert stash == [int(value * scale) for value in (538, 1224, 972)]
    inventory_x, *_ = ui.regions["slots_3x11"]
    assert inventory_x == pytest.approx(right - (3840 - 2536) * scale, abs=1)
    assert ui.item_centers[0] == (pytest.approx(right - (3840 - 2994) * scale, abs=1), int(244 * scale))
