import numpy as np
import pytest

from src.settings.scaling import ResManager, _ResTransformer

_PIXELS = [np.array([0, 0]), np.array([3840, 0]), np.array([0, 2160]), np.array([3840, 2160])]
_TESTS = [
    ("1920x1080", [(0, 0), (1920, 0), (0, 1080), (1920, 1080)]),
    ("1920x540", [(150, 0), (1770, 0), (150, 540), (1770, 540)]),
    ("2560x1080", [(0, 0), (2560, 0), (0, 1080), (2560, 1080)]),
    ("2560x1440", [(0, 0), (2560, 0), (0, 1440), (2560, 1440)]),
    ("2560x1600", [(0, 0), (2560, 0), (0, 1600), (2560, 1600)]),
    ("2560x720", [(200, 0), (2360, 0), (200, 720), (2360, 720)]),
    ("3440x1440", [(0, 0), (3440, 0), (0, 1440), (3440, 1440)]),
    ("3840x1080", [(300, 0), (3540, 0), (300, 1080), (3540, 1080)]),
    ("3840x1600", [(0, 0), (3840, 0), (0, 1600), (3840, 1600)]),
    ("3840x2160", [(0, 0), (3840, 0), (0, 2160), (3840, 2160)]),
    ("5120x1440", [(400, 0), (4720, 0), (400, 1440), (4720, 1440)]),
]


@pytest.mark.parametrize(("resolution", "corners"), _TESTS, ids=[res for res, _ in _TESTS])
def test_resolution_scales_the_window_and_offsets_ultrawide_corners(resolution, corners) -> None:
    manager = ResManager()
    manager.set_resolution(resolution)
    assert manager.resolution == tuple(map(int, resolution.split("x")))
    assert manager.pos.window_dimensions == corners[-1]
    transform = _ResTransformer(resolution)
    for pixel, expected in zip(_PIXELS, corners, strict=True):
        np.testing.assert_array_equal(transform._transform_array(pixel), expected)


def test_templates() -> None:
    templates = ResManager().templates
    assert {"stash_menu_icon", "stash_menu_icon_medium"} <= templates.keys()
    for template in templates.values():
        assert template.img_bgr is not None
        assert template.img_gray is not None
        assert template.img_gray.shape == template.img_bgr.shape[:2]
