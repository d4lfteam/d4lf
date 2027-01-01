import cv2
import numpy as np

from src.perception.image import compare_histograms, crop


def test_crop() -> None:
    img = np.zeros((10, 10))
    roi = (2, 2, 6, 6)
    cropped = crop(img, roi)
    assert cropped.shape == (6, 6)


def test_identical_crops_skip_histograms(mocker):
    histogram = mocker.spy(cv2, "calcHist")
    image = np.zeros((200, 300, 4), np.uint8)[:, 30:220]
    assert compare_histograms(image, image.copy()) == 1
    histogram.assert_not_called()


def test_histograms_use_only_blue_in_strided_bgra_frames():
    frame = np.zeros((200, 300, 4), np.uint8)
    image = frame[:, 30:220]
    other = image.copy()
    other[:, :, 1:] = 255
    assert compare_histograms(image, other) == 1
    other[:, :, 0] = 255
    assert compare_histograms(image, other) < 0.99
