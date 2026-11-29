from typing import TYPE_CHECKING

import pytest

from src.automation.mouse import bezier_points, ease_out_quad, human_curve

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_bezier_points_include_endpoints() -> None:
    assert bezier_points(2, [(0, 0), (10, 10)]) == [(0.0, 0.0), (10.0, 10.0)]


def test_ease_out_quad_decelerates_between_zero_and_one() -> None:
    assert ease_out_quad(0.0) == 0.0
    assert ease_out_quad(0.5) == 0.75
    assert ease_out_quad(1.0) == 1.0


def test_human_curve_samples_distorted_points_with_ease_out(mocker: MockerFixture) -> None:
    rng = mocker.patch("src.automation.mouse.np.random.default_rng").return_value
    rng.choice.side_effect = [(3, 6), (3, 6)]
    rng.random.side_effect = [0.0, 0.9] * 3 + [0.0]
    rng.normal.return_value = 2.0

    points = human_curve((0, 0), (9, 9), 2, 5)

    # The knots give a straight diagonal. Distortion adds 2 to y at odd indices.
    # Ease-out samples indices 0, 3, 6, 7, and 8 of the nine points.
    expected = [(0.0, 0.0), (3.375, 5.375), (6.75, 6.75), (7.875, 9.875), (9.0, 9.0)]
    for point, expected_point in zip(points, expected, strict=True):
        assert point == pytest.approx(expected_point)
