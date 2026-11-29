import logging
from copy import deepcopy

import cv2
import numpy as np

LOGGER = logging.getLogger(__name__)
BGRA_CHANNEL_COUNT = 4
OPENCV_HUE_WRAP_POINT = 180


def crop(img: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    """Cuts an image according to a region of interest.

    :param img: Source image.
    :param roi: Region of interest in the format (x, y, w, h).
    :return: Cropped image.
    """
    x, y, w, h = roi
    height, width = img.shape[:2]

    # Ensure the ROI is within the dimensions of the image
    if x < 0 or y < 0 or x + w > width or y + h > height:
        LOGGER.debug(f"The region of interest {roi} is not within the dimensions of the image {img.shape[:2]}.")
        return img
    return img[y : y + h, x : x + w]


def alpha_to_mask(img: np.ndarray) -> np.ndarray | None:
    """Creates a mask from an image where alpha == 0.

    :param img: Source image.
    :return: Mask, or None if the image has no alpha channel or the minimum alpha value is not 0.
    """
    if img.shape[2] == BGRA_CHANNEL_COUNT and np.min(img[:, :, 3]) == 0:
        _, mask = cv2.threshold(img[:, :, 3], 1, 255, cv2.THRESH_BINARY)
        return mask
    return None


def color_filter(
    img: np.ndarray, color_range: list[np.ndarray], calc_filtered_img: bool = True
) -> tuple[np.ndarray, np.ndarray | None]:
    color_ranges = []
    # ex: [array([ -9, 201,  25]), array([ 9, 237,  61])]
    if color_range[0][0] < 0:
        lower_range = deepcopy(color_range)
        lower_range[0][0] = 0
        color_ranges.append(lower_range)
        upper_range = deepcopy(color_range)
        upper_range[0][0] = OPENCV_HUE_WRAP_POINT + color_range[0][0]
        upper_range[1][0] = OPENCV_HUE_WRAP_POINT
        color_ranges.append(upper_range)
    # ex: [array([ 170, 201,  25]), array([ 188, 237,  61])]
    elif color_range[1][0] > OPENCV_HUE_WRAP_POINT:
        upper_range = deepcopy(color_range)
        upper_range[1][0] = OPENCV_HUE_WRAP_POINT
        color_ranges.append(upper_range)
        lower_range = deepcopy(color_range)
        lower_range[0][0] = 0
        lower_range[1][0] = color_range[1][0] - OPENCV_HUE_WRAP_POINT
        color_ranges.append(lower_range)
    else:
        color_ranges.append(color_range)
    color_masks = []
    hsv_img = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    for color_range in color_ranges:
        mask = cv2.inRange(hsv_img, color_range[0], color_range[1])
        color_masks.append(mask)
    color_mask = np.bitwise_or.reduce(color_masks) if len(color_masks) > 0 else color_masks[0]
    if calc_filtered_img:
        filtered_img = cv2.bitwise_and(img, img, mask=color_mask)
        return color_mask, filtered_img
    return color_mask, None


def compare_histograms(image_a: np.ndarray, image_b: np.ndarray) -> float:
    hist_a = cv2.calcHist([image_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([image_b], [0], None, [256], [0, 256])
    hist_a = cv2.normalize(hist_a, hist_a).flatten()
    hist_b = cv2.normalize(hist_b, hist_b).flatten()

    # Compute correlation between histograms
    return cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
