import ctypes
import sys
from threading import RLock

import numpy as np
import pytest

if sys.platform != "win32":
    pytest.skip("Desktop Duplication requires Windows", allow_module_level=True)

from win32more.Windows.Win32.Graphics.Dxgi.Common import (
    DXGI_MODE_ROTATION_IDENTITY,
    DXGI_MODE_ROTATION_ROTATE90,
    DXGI_MODE_ROTATION_ROTATE180,
    DXGI_MODE_ROTATION_ROTATE270,
)

from src.perception.capture.desktop import DXGI_ERROR_WAIT_TIMEOUT, Desktop, _Display, _Readback, _texture_region


@pytest.fixture
def display(mocker):
    desktop = _Display.__new__(_Display)
    desktop.rotation = DXGI_MODE_ROTATION_IDENTITY
    desktop.bounds = (-1920, 0, 1920, 1080)
    desktop.snapshot = None
    desktop._mapped = None
    desktop.readback = mocker.MagicMock()
    desktop.duplication = mocker.Mock()
    desktop.duplication.ReleaseFrame.return_value = 0
    mocker.patch("src.perception.capture.desktop.IDXGIResource")
    return desktop


def _presents(desktop, *values):
    events = iter(values)

    def acquire(timeout, info, frame):
        present = next(events)
        if present is None:
            return DXGI_ERROR_WAIT_TIMEOUT
        info.LastPresentTime = present
        return 0

    desktop.duplication.AcquireNextFrame.side_effect = acquire


def test_first_mouse_update_is_not_an_image_and_subsequent_timeout_uses_latest_desktop(display):
    desktop = display
    _presents(desktop, 0, 0, 0, 123, None, None, 456)
    roi = (-1800, 100, 240, 120)
    first = np.arange(120 * 240 * 4, dtype=np.uint8).reshape(120, 240, 4)
    desktop.readback.read.return_value = first
    desktop.grab(roi)
    subregion = desktop.grab((-1799, 100, 60, 40))
    np.testing.assert_array_equal(subregion, first[:40, 1:61])
    desktop.readback.read.assert_called_once()
    assert desktop.duplication.ReleaseFrame.call_count == 4
    desktop.readback.context.CopyResource.assert_called_once()
    desktop.grab((-1600, 100, 80, 40))
    desktop.readback.read.assert_called_with(desktop.snapshot, 320, 100, 80, 40)
    desktop.readback.context.CopyResource.assert_called_once()
    desktop.grab(roi)
    assert desktop.readback.context.CopyResource.call_count == 2


def test_readback_preserves_pitch_and_keeps_mapping_until_last_view_is_released(mocker):
    pool = _Readback.__new__(_Readback)
    pool.idle = {}
    pool.context = mocker.Mock()
    pool.lock = RLock()
    pool.fence = mocker.Mock()
    pool.fence.EnqueueSetEvent.return_value = 0
    pool.ready = 1
    mocker.patch("src.perception.capture.desktop.WaitForSingleObject", return_value=0)
    texture = mocker.patch.object(pool, "texture").return_value
    data = (ctypes.c_ubyte * 16)(1, 2, 3, 4, 0, 0, 0, 0, 5, 6, 7, 8)

    def map_texture(target, subresource, mode, flags, mapped):
        mapped.pData = ctypes.addressof(data)
        mapped.RowPitch = 8
        return 0

    pool.context.Map.side_effect = map_texture
    image = pool.read(mocker.Mock(), 0, 0, 1, 2)
    assert not image.flags.writeable
    view = image[1:]
    del image
    pool.context.Unmap.assert_not_called()
    np.testing.assert_array_equal(view, [[[5, 6, 7, 8]]])
    del view
    pool.context.Unmap.assert_called_once_with(texture, 0)
    assert pool.idle == {(1, 2): texture}


def test_window_can_move_and_span_monitors_at_different_offsets(mocker):
    desktop = Desktop.__new__(Desktop)
    desktop.factory = mocker.Mock()
    left, right = mocker.Mock(), mocker.Mock()
    left.bounds = (-1920, -400, 1920, 1080)
    right.bounds = (0, 0, 3840, 2160)
    desktop.displays = [left, right]
    left.grab.side_effect = lambda rect: np.full((rect[3], rect[2], 4), 11, np.uint8)
    right.grab.side_effect = lambda rect: np.full((rect[3], rect[2], 4), 22, np.uint8)
    assert np.all(desktop.grab({"left": 32, "top": 11, "width": 40, "height": 30}) == 22)
    left.grab.assert_not_called()
    assert np.all(desktop.grab({"left": -1440, "top": -100, "width": 40, "height": 30}) == 11)
    both = desktop.grab({"left": -25, "top": -12, "width": 40, "height": 30})
    assert not both.flags.writeable
    assert np.all(both[:, :25] == 11)
    assert np.all(both[:12, 25:] == 0)
    assert np.all(both[12:, 25:] == 22)
    left.grab.assert_called_with((-25, -12, 25, 30))
    right.grab.assert_called_with((0, 0, 15, 18))


@pytest.mark.parametrize(
    ("rotation", "turns"),
    [
        (DXGI_MODE_ROTATION_IDENTITY, 0),
        (DXGI_MODE_ROTATION_ROTATE90, 1),
        (DXGI_MODE_ROTATION_ROTATE180, 2),
        (DXGI_MODE_ROTATION_ROTATE270, 3),
    ],
)
def test_rotated_monitor_reads_the_requested_rectangle(rotation, turns):
    desktop = np.arange(63).reshape(7, 9)
    texture = np.rot90(desktop, turns)
    (x, y, w, h), undo = _texture_region((2, 1, 5, 3), 9, 7, rotation)
    np.testing.assert_array_equal(np.rot90(texture[y : y + h, x : x + w], undo), desktop[1:4, 2:7])


def test_resolution_change_during_idle_requires_new_display_bounds(mocker):
    display = _Display.__new__(_Display)
    display.output = mocker.Mock()
    display.duplication = None
    display.bounds = (0, 0, 3840, 2160)

    def changed(desc):
        desc.AttachedToDesktop = True
        desc.DesktopCoordinates.right = 1920
        desc.DesktopCoordinates.bottom = 1080
        return 0

    display.output.GetDesc.side_effect = changed
    with pytest.raises(OSError, match="geometry"):
        display._update(mocker.Mock(), (0, 0, 80, 40))
    display.output.DuplicateOutput.assert_not_called()


def test_small_capture_reads_before_release_and_reuses_only_covered_pixels(display):
    _presents(display, 123, None, 0, None, 456)
    roi = (-1800, 100, 80, 40)
    first = np.ones((40, 80, 4), np.uint8)
    second = np.zeros_like(first)

    def read(_texture, x, y, width, height):
        assert (y, width, height) == (100, 80, 40)
        if x == 120:
            display.duplication.ReleaseFrame.assert_not_called()
            return first
        assert x == 320
        return second

    display.readback.read.side_effect = read
    np.testing.assert_array_equal(display.grab(roi), first)
    assert np.shares_memory(display.grab((-1799, 100, 60, 40)), first)
    np.testing.assert_array_equal(display.grab(roi), first)
    with pytest.raises(TimeoutError, match="covering"):
        display.grab((-1600, 100, 80, 40))
    assert display.duplication.AcquireNextFrame.call_args.args[0] > 0
    np.testing.assert_array_equal(display.grab((-1600, 100, 80, 40)), second)
    display.readback.context.CopyResource.assert_not_called()
    display.readback.texture.assert_not_called()
    assert display.duplication.ReleaseFrame.call_count == 3


def test_direct_read_invalidates_old_snapshot_and_releases_on_failure(display):
    _presents(display, 123, 456)
    display.grab((-1800, 100, 500, 500))
    assert display.snapshot is not None
    display.readback.read.side_effect = OSError("map failed")
    with pytest.raises(OSError, match="map failed"):
        display.grab((-1800, 100, 80, 40))
    assert display.snapshot is display._mapped is None
    assert display.duplication.ReleaseFrame.call_count == 2


def test_new_region_after_icon_skips_pointer_only_frame_and_reads_rotated_display(display):
    _presents(display, 123, 0, 456)
    display.rotation = DXGI_MODE_ROTATION_ROTATE90
    pixels = np.arange(20 * 40 * 4, dtype=np.uint8).reshape(20, 40, 4)
    display.readback.read.return_value = np.rot90(pixels)
    display.grab((-1800, 100, 40, 20))
    image = display.grab((-1600, 80, 40, 20))
    assert display.readback.read.call_args.args[1:] == (80, 1560, 20, 40)
    np.testing.assert_array_equal(image, pixels)
    assert not image.flags.writeable
    assert display.duplication.ReleaseFrame.call_count == 3
