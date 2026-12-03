import cv2
import numpy as np

BGRA_CHANNEL_COUNT = 4


def crop(img: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = roi
    return img[y : y + h, x : x + w]


def alpha_to_mask(img: np.ndarray) -> np.ndarray | None:
    if img.shape[2] == BGRA_CHANNEL_COUNT and np.min(img[:, :, 3]) == 0:
        _, mask = cv2.threshold(img[:, :, 3], 1, 255, cv2.THRESH_BINARY)
        return mask
    return None


def compare_histograms(image_a: np.ndarray, image_b: np.ndarray) -> float:
    hist_a = cv2.calcHist([image_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([image_b], [0], None, [256], [0, 256])
    hist_a = cv2.normalize(hist_a, hist_a).flatten()
    hist_b = cv2.normalize(hist_b, hist_b).flatten()

    return cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
