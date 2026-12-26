import numpy as np
import pytest

from src.perception import run_until_condition
from src.perception.capture.core import Cam


@pytest.fixture
def camera(monkeypatch):
    monkeypatch.setattr(Cam, "_instance", None)
    cam = Cam()
    yield cam
    cam._capture_worker.close()


def test_grab_discards_frame_captured_before_window_restart(camera, mocker) -> None:
    old_frame = np.zeros((1, 1, 4), dtype=np.uint8)
    new_frame = np.full((1, 1, 4), 255, dtype=np.uint8)
    camera.update_window_pos(10, 20, 1000, 800)

    def grab(roi):
        if roi["left"] == 10:
            camera.reset_window_position()
            camera.update_window_pos(100, 200, 1000, 800)
            return old_frame
        return new_frame

    mocker.patch("src.perception.capture.worker._open_desktop").return_value.grab.side_effect = grab

    image = camera.grab()

    np.testing.assert_array_equal(image, new_frame)


def test_partial_capture_uses_screen_offset_and_keeps_full_frame_cache(camera, mocker) -> None:
    camera.update_window_pos(110, 60, 1920, 1080)
    partial = np.zeros((10, 20, 4), dtype=np.uint8)
    full = np.ones((1080, 1920, 4), dtype=np.uint8)
    grab = mocker.patch.object(camera._capture_worker, "grab", side_effect=[partial, full, partial])
    region = (40, 30, 20, 10)
    assert camera.grab(region=region) is partial
    grab.assert_called_once_with({"left": 150, "top": 90, "width": 20, "height": 10})
    assert camera.grab() is full
    assert np.shares_memory(camera.grab(region=region), full)
    assert camera.grab(force_new=True, region=region) is partial
    assert camera.cached_img is full


def test_idle_worker_drops_cached_full_frame_without_invalidating_views(camera, mocker):
    mocker.patch("src.perception.capture.worker.IDLE_SECONDS", 0.02)
    desktop = mocker.patch("src.perception.capture.worker._open_desktop").return_value
    desktop.grab.return_value = np.full((4, 4, 4), 39, np.uint8)
    camera.update_window_pos(-1920, 0, 1920, 1080)
    view = camera.grab()[:2]
    _, idle = run_until_condition(lambda: desktop.suspend.called, bool, timeout=1)
    assert idle
    assert camera.cached_img is None
    assert np.all(view == 39)
