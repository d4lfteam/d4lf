from src.automation.mouse import bezier_points, ease_out_quad, human_curve


def test_bezier_points_include_endpoints() -> None:
    assert bezier_points(2, [(0, 0), (10, 10)]) == [(0.0, 0.0), (10.0, 10.0)]


def test_ease_out_quad_decelerates_between_zero_and_one() -> None:
    assert ease_out_quad(0.0) == 0.0
    assert ease_out_quad(0.5) == 0.75
    assert ease_out_quad(1.0) == 1.0


def test_human_curve_samples_target_points_from_start_to_end() -> None:
    points = human_curve((0, 0), (200, 100), 16, 12)
    assert len(points) == 12
    assert points[0] == (0.0, 0.0)
    assert points[-1] == (200.0, 100.0)
