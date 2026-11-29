from src.perception.roi import get_center, intersect


def test_get_center() -> None:
    # Test with a rectangle
    roi = (2, 2, 6, 6)
    center = get_center(roi)
    assert center == (5, 5)


def test_intersect() -> None:
    # Test with intersecting rectangles
    rects = [(2, 2, 6, 6), (4, 4, 6, 6)]
    intersection = intersect(rects)
    assert intersection == (4, 4, 4, 4)

    # Test with non-intersecting rectangles
    rects = [(2, 2, 2, 2), (5, 5, 2, 2)]
    intersection = intersect(rects)
    assert intersection is None

    intersection = intersect([(2, 2, 6, 6)], [(4, 4, 6, 6)])
    assert intersection == (4, 4, 4, 4)

    intersection = intersect([2, 2, 6, 6], [4, 4, 6, 6])
    assert intersection == (4, 4, 4, 4)
