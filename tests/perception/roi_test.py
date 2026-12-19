from src.perception.roi import get_center, intersect, to_grid


def test_get_center() -> None:
    roi = (2, 2, 6, 6)
    center = get_center(roi)
    assert center == (5, 5)


def test_intersect() -> None:
    assert intersect((2, 2, 6, 6), (4, 4, 6, 6)) == (4, 4, 4, 4)
    assert intersect((2, 2, 2, 2), (5, 5, 2, 2)) is None
    assert intersect([2, 2, 6, 6], [4, 4, 6, 6]) == (4, 4, 4, 4)


def test_grid_distributes_extra_pixels_to_first_rows_and_columns() -> None:
    assert to_grid((10, 20, 7, 5), 2, 3) == [
        (10, 20, 3, 3),
        (13, 20, 2, 3),
        (15, 20, 2, 3),
        (10, 23, 3, 2),
        (13, 23, 2, 2),
        (15, 23, 2, 2),
    ]
