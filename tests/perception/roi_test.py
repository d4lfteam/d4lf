from src.perception.roi import get_center, intersect


def test_get_center() -> None:
    roi = (2, 2, 6, 6)
    center = get_center(roi)
    assert center == (5, 5)


def test_intersect() -> None:
    assert intersect((2, 2, 6, 6), (4, 4, 6, 6)) == (4, 4, 4, 4)
    assert intersect((2, 2, 2, 2), (5, 5, 2, 2)) is None
    assert intersect([2, 2, 6, 6], [4, 4, 6, 6]) == (4, 4, 4, 4)
