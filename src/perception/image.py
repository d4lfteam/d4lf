from typing import TYPE_CHECKING

import cv2

if TYPE_CHECKING:
    import numpy as np


def crop(img: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = roi
    return img[y : y + h, x : x + w]


def compare_histograms(image_a: np.ndarray, image_b: np.ndarray) -> float:
    hist_a = cv2.calcHist([image_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([image_b], [0], None, [256], [0, 256])
    hist_a = cv2.normalize(hist_a, hist_a).flatten()
    hist_b = cv2.normalize(hist_b, hist_b).flatten()

    return cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
