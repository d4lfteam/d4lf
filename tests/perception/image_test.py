import numpy as np

from src.perception.image import crop


def test_crop() -> None:
    img = np.zeros((10, 10))
    roi = (2, 2, 6, 6)
    cropped = crop(img, roi)
    assert cropped.shape == (6, 6)
