from threading import Event

import cv2
import numpy as np

from src.perception import screenshot as screenshot_module
from src.perception.screenshot import save_diagnostic, screenshot


def test_screenshot_writes_the_supplied_image(tmp_path, mocker) -> None:
    mocker.patch.object(screenshot_module, "SCREENSHOT_DIR", tmp_path / "screenshots")

    screenshot("tooltip", np.full((3, 4, 4), 7, dtype=np.uint8))

    (path,) = (tmp_path / "screenshots").glob("tooltip_*.png")
    saved = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    assert saved is not None
    np.testing.assert_array_equal(saved, np.full((3, 4, 3), 7))


def test_diagnostic_writer_bounds_pending_frames(mocker) -> None:
    started, release, finished = Event(), Event(), Event()
    written = []

    def write(name, img):
        written.append(name)
        started.set()
        assert release.wait(2)
        if name == "second":
            finished.set()

    mocker.patch.object(screenshot_module, "screenshot", side_effect=write)
    frame = np.zeros((3, 4, 3), dtype=np.uint8)
    try:
        save_diagnostic("first", frame)
        assert started.wait(2)
        save_diagnostic("second", frame)
        save_diagnostic("third", frame)
    finally:
        release.set()
    assert finished.wait(2)
    assert written == ["first", "second"]
