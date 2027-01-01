import cv2
import numpy as np
import pytest

from src.perception.image import compare_histograms, crop, identical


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


@pytest.mark.parametrize("channels", [3, 4])
def test_equality_ignores_padding_and_checks_last_byte(channels):
    a = np.zeros((20, 40, channels), np.uint8)
    b = np.ones((20, 50, channels), np.uint8)
    b[:, :40] = a
    a.flags.writeable = False
    assert identical(a, a[:])
    assert identical(a, b[:, :40])
    assert not identical(a, b)
    b[-1, 39, -1] = 1
    assert not identical(a, b[:, :40])
    assert not identical(a[::-1], b[::-1, :40])


def test_nonpacked_pixels_and_shared_origin_with_different_pitch():
    frame = np.zeros((8, 10, 3), np.uint8)
    frame[2, 4, 0] = 1
    assert not identical(frame[:4], frame[::2])
    assert identical(frame[:, ::2], frame[:, ::2].copy())
    assert not identical(frame[:, ::2], frame[:, 1::2])
    assert identical(frame[:, :, 0], frame[:, :, 0].copy())
