from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

type Rectangle = tuple[int, int, int, int]


def get_center(roi: tuple[int, int, int, int]) -> tuple[int, int]:
    x, y, w, h = roi
    return round(x + w / 2), round(y + h / 2)


def intersect(*rects: Sequence[int]) -> Rectangle | None:
    x = max(rect[0] for rect in rects)
    y = max(rect[1] for rect in rects)
    x_end = min(rect[0] + rect[2] for rect in rects)
    y_end = min(rect[1] + rect[3] for rect in rects)
    return (x, y, x_end - x, y_end - y) if x < x_end and y < y_end else None


def to_grid(roi: Rectangle, rows: int, columns: int) -> list[Rectangle]:
    x_min, y_min, width, height = roi
    cell_width, extra_width = divmod(width, columns)
    cell_height, extra_height = divmod(height, rows)
    rectangles: list[Rectangle] = []
    y = y_min
    for row in range(rows):
        h = cell_height + (row < extra_height)
        x = x_min
        for column in range(columns):
            w = cell_width + (column < extra_width)
            rectangles.append((x, y, w, h))
            x += w
        y += h
    return rectangles
