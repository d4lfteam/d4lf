import operator
from collections.abc import Iterable
from numbers import Integral
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    import numpy as np

RECTANGLE_VALUE_COUNT = 4

type Rectangle = tuple[int, int, int, int]
type RoiCoordinate = int | np.integer
type RoiValues = tuple[RoiCoordinate | Iterable[RoiCoordinate], ...]
type RoiInput = RoiCoordinate | Iterable[RoiCoordinate] | Iterable[Iterable[RoiCoordinate]] | RoiValues


def fit_roi_to_window_size(roi: Rectangle | np.ndarray, size: tuple[int, int]) -> tuple[bool, Rectangle | None]:
    ww, wh = size
    x, y, w, h = roi

    success = True

    # Check if the ROI is entirely out of bounds
    if x >= ww or y >= wh:
        return False, None

    # Adjust the width and height to fit within the window
    if x + w > ww:
        w = ww - x
    if y + h > wh:
        h = wh - y

    # Check if ROI is valid after adjustments
    if w <= 0 or h <= 0:
        return False, None

    updated_roi = (x, y, w, h)
    return success, (int(updated_roi[0]), int(updated_roi[1]), int(updated_roi[2]), int(updated_roi[3]))


def get_center(roi: tuple[int, int, int, int]) -> tuple[int, int]:
    """Finds the center of a region of interest.

    :param roi: Region of interest in the format (x, y, w, h).
    :return: Coordinates of the center.
    """
    x, y, w, h = roi
    return round(x + w / 2), round(y + h / 2)


def _as_values(value: RoiInput) -> RoiValues | None:
    if not isinstance(value, Iterable):
        return None
    try:
        return cast("RoiValues", tuple(value))
    except TypeError:
        return None


def _as_rectangle(value: RoiInput | RoiValues) -> Rectangle | None:
    values = _as_values(value)
    if values is None:
        return None
    if len(values) != RECTANGLE_VALUE_COUNT or not all(isinstance(item, Integral) for item in values):
        return None
    x, y, width, height = values
    if (
        not isinstance(x, Integral)
        or not isinstance(y, Integral)
        or not isinstance(width, Integral)
        or not isinstance(height, Integral)
    ):
        return None
    return int(x), int(y), int(width), int(height)


def intersect(*rects: RoiInput) -> Rectangle | None:
    """Finds the intersection of multiple rectangles.

    :param rects: The rectangles to intersect. Each rectangle is represented as a tuple of four integers (x_min, y_min, width, height).
    :return: The intersection of all rectangles, represented as (x_min, y_min, width, height), or None if there is no intersection.
    """
    normalized_rects: list[Rectangle] = []
    for rect in rects:
        rect_values = _as_values(rect)
        if rect_values is None:
            return None
        if direct_rect := _as_rectangle(rect_values):
            normalized_rects.append(direct_rect)
            continue
        for nested_rect in rect_values:
            if not isinstance(nested_rect, Iterable):
                return None
            normalized_rect = _as_rectangle(nested_rect)
            if normalized_rect is None:
                return None
            normalized_rects.append(normalized_rect)

    if not normalized_rects:
        return None
    max_x_min = max(rect[0] for rect in normalized_rects)
    max_y_min = max(rect[1] for rect in normalized_rects)
    min_x_max = min(rect[0] + rect[2] for rect in normalized_rects)
    min_y_max = min(rect[1] + rect[3] for rect in normalized_rects)

    if max_x_min < min_x_max and max_y_min < min_y_max:
        return max_x_min, max_y_min, min_x_max - max_x_min, min_y_max - max_y_min
    return None


def to_grid(roi: Rectangle, rows: int, columns: int) -> list[Rectangle]:
    """Splits a rectangle of interest (ROI) into a grid of smaller rectangles.

    :param roi: The rectangle to split, represented as (x_min, y_min, width, height).
    :param rows: The number of rows in the grid.
    :param columns: The number of columns in the grid.
    :return: A set of rectangles representing the grid. Each rectangle is represented as (x_min, y_min, width, height).
    """
    x_min, y_min, width, height = roi
    base_cell_width = width // columns
    base_cell_height = height // rows

    extra_width = width % columns
    extra_height = height % rows

    rectangles: list[Rectangle] = []
    for i in range(rows):
        for j in range(columns):
            cell_width = base_cell_width + (1 if j < extra_width else 0)
            cell_height = base_cell_height + (1 if i < extra_height else 0)
            cell_x_min = x_min + sum(base_cell_width + (1 if k < extra_width else 0) for k in range(j))
            cell_y_min = y_min + sum(base_cell_height + (1 if k < extra_height else 0) for k in range(i))
            rectangles.append((cell_x_min, cell_y_min, cell_width, cell_height))

    rectangles.sort(key=operator.itemgetter(1, 0))  # sort row major
    return rectangles
