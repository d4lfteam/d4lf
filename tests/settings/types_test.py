import numpy as np

from src.settings.types import Template


def test_template_defaults_are_empty_and_optional() -> None:
    template = Template()
    assert not template.name
    assert template.img_bgr is None
    assert template.img_gray is None


def test_template_from_image_separates_color_and_transparency() -> None:
    image = np.full((2, 2, 4), 255, dtype=np.uint8)
    image[0, 0, 3] = 0
    template = Template.from_image(image)
    np.testing.assert_array_equal(template.img_bgr, image[:, :, :3])
    np.testing.assert_array_equal(template.img_gray, image[:, :, 0])
    np.testing.assert_array_equal(template.alpha_mask, image[:, :, 3])
    assert Template.from_image(image[:, :, :3]).alpha_mask is None
