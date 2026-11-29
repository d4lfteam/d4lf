import numpy as np
import pytest

from src.perception.image import alpha_to_mask, color_filter, crop


def test_crop() -> None:
    # Test with a valid ROI
    img = np.zeros((10, 10))
    roi = (2, 2, 6, 6)
    cropped = crop(img, roi)
    assert cropped.shape == (6, 6)

    # Test with an invalid ROI
    roi = (-1, -1, 11, 11)
    cropped = crop(img, roi)
    assert np.array_equal(cropped, img)


def test_alpha_to_mask() -> None:
    # Test with an image that has an alpha channel
    img = np.zeros((10, 10, 4), dtype=np.uint8)
    img[0, 0, 3] = 255
    mask = alpha_to_mask(img)
    assert mask is not None

    # Test with an image that does not have an alpha channel
    img = np.zeros((10, 10, 3), dtype=np.uint8)
    assert alpha_to_mask(img) is None


@pytest.fixture
def filter_img() -> np.ndarray:
    return np.random.default_rng().integers(0, 255, (100, 100, 3), dtype=np.uint8)


@pytest.fixture
def color_range() -> list[np.ndarray]:
    return [np.array([0, 0, 0]), np.array([180, 255, 255])]


def test_color_filter_mask_shape(filter_img: np.ndarray, color_range: list[np.ndarray]) -> None:
    color_mask, _ = color_filter(filter_img, color_range, calc_filtered_img=False)
    assert color_mask.shape == filter_img.shape[:2]


def test_color_filter_no_img(filter_img: np.ndarray, color_range: list[np.ndarray]) -> None:
    _, img = color_filter(filter_img, color_range, calc_filtered_img=False)
    assert img is None


def test_color_filter_with_img(filter_img: np.ndarray, color_range: list[np.ndarray]) -> None:
    _, img = color_filter(filter_img, color_range, calc_filtered_img=True)
    assert isinstance(img, np.ndarray)
