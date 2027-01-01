from typing import TYPE_CHECKING

import cv2

if TYPE_CHECKING:
    import numpy as np


def crop(img: np.ndarray, roi: tuple[int, int, int, int] | list[int]) -> np.ndarray:
    x, y, w, h = roi
    return img[y : y + h, x : x + w]


def identical(a: np.ndarray, b: np.ndarray) -> bool:
    return a.shape == b.shape and cv2.norm(a, b, cv2.NORM_INF) == 0


def compare_histograms(image_a: np.ndarray, image_b: np.ndarray) -> float:
    if identical(image_a, image_b):
        return 1.0
    hist_a = cv2.calcHist([image_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([image_b], [0], None, [256], [0, 256])
    return cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
