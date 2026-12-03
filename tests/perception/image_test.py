import numpy as np

from src.perception.image import alpha_to_mask, crop


def test_crop() -> None:
    img = np.zeros((10, 10))
    roi = (2, 2, 6, 6)
    cropped = crop(img, roi)
    assert cropped.shape == (6, 6)


def test_alpha_to_mask() -> None:
    img = np.zeros((10, 10, 4), dtype=np.uint8)
    img[0, 0, 3] = 255
    mask = alpha_to_mask(img)
    assert mask is not None

    img = np.zeros((10, 10, 3), dtype=np.uint8)
    assert alpha_to_mask(img) is None
