from importlib import import_module
from threading import Event

import cv2
import numpy as np

from src.perception.screenshot import save_diagnostic, screenshot


def test_screenshot_writes_the_supplied_image_without_a_timestamp(tmp_path) -> None:
    image = np.zeros((3, 4, 3), dtype=np.uint8)

    screenshot(name="tooltip", path=str(tmp_path), img=image, timestamp=False)

    saved = cv2.imread(str(tmp_path / "tooltip.png"))
    assert saved is not None
    assert saved.shape == image.shape


def test_diagnostic_writer_bounds_pending_frames(mocker) -> None:
    module = import_module("src.perception.screenshot")
    started, release, finished = Event(), Event(), Event()
    written = []

    def write(name, img):
        written.append(name)
        started.set()
        assert release.wait(2)
        if name == "second":
            finished.set()

    mocker.patch.object(module, "screenshot", side_effect=write)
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
