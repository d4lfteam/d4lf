from src.paragon.overlay.contracts import ParagonOverlayContract
from src.paragon.overlay.grid import OverlayGridMixin


def test_overlay_grid_uses_the_shared_overlay_contract() -> None:
    assert issubclass(OverlayGridMixin, ParagonOverlayContract)


def test_grid_drag_translates_canvas_and_hit_bounds(mocker) -> None:
    grid = mocker.Mock()
    grid._dragging_grid = True
    grid._cfg.is_collapsed = False
    grid._drag_start_grid = (20, 40)
    grid._drag_start_xy = (100, 100)
    grid.grid_x, grid.grid_y = 22, 43
    grid._border_rect = (20, 41, 500, 521)
    event = mocker.Mock(x_root=105, y_root=99)
    OverlayGridMixin._on_grid_drag_move(grid, event)
    grid.canvas.move.assert_called_once_with("all", 3, -4)
    assert grid._border_rect == (23, 37, 503, 517)
    assert (grid.grid_x, grid.grid_y) == (25, 39)
    grid.redraw.assert_not_called()
