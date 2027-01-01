from typing import TYPE_CHECKING

import cv2

if TYPE_CHECKING:
    import numpy as np

MIN_ARROW_BALANCE = 12
MIN_RED_EXCESS = 30


def has_sort_button(panel: np.ndarray) -> bool:
    _, mask = cv2.threshold(cv2.extractChannel(panel, 1), 95, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    up = []
    down = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (0.24 * len(panel) <= h <= 0.42 * len(panel) and 0.2 * h <= w <= 0.48 * h):
            continue
        arrow = mask[y : y + h, x : x + w]
        # The arrowhead fills more of its half than the shaft does.
        balance = cv2.mean(arrow[: h // 2])[0] - cv2.mean(arrow[-(h // 2) :])[0]
        if balance > MIN_ARROW_BALANCE:
            up.append((x, y, w, h))
        elif balance < -MIN_ARROW_BALANCE:
            down.append((x, y, w, h))
    for x, y, w, h in up:
        for right, top, width, _ in down:
            if abs(y - top) > h * 0.15 or not w <= right - x <= h * 0.55:
                continue
            blue, _, red, _ = cv2.mean(panel[y : y + h, x : right + width])
            if red - blue > MIN_RED_EXCESS:
                return True
    return False
