from threading import current_thread
from typing import TYPE_CHECKING

import numpy as np
from mss import ScreenShot

from src.perception.capture.worker import CaptureWorker

if TYPE_CHECKING:
    from src.perception.capture import WindowROI


def test_capture_worker_reuses_mss_and_returns_views_of_independent_frames(mocker) -> None:
    roi: WindowROI = {"top": 0, "left": 0, "width": 1, "height": 1}
    first = ScreenShot(bytearray([1, 2, 3, 0]), dict(roi))
    second = ScreenShot(bytearray([4, 5, 6, 0]), dict(roi))
    frames = iter([first, second])
    threads = []

    def grab(_roi):
        threads.append(current_thread())
        return next(frames)

    capture = mocker.patch("src.perception.capture.worker.MSS").return_value
    capture.__enter__.return_value.grab.side_effect = grab
    capture.__exit__.side_effect = lambda *_args: threads.append(current_thread())

    worker = CaptureWorker()
    try:
        first_image = worker.grab(roi)
        second_image = worker.grab(roi)
    finally:
        worker.close()

    capture.__enter__.assert_called_once()
    capture.__exit__.assert_called_once()
    assert threads[0] is threads[1] is threads[2]
    assert threads[0] is not current_thread()
    assert np.shares_memory(first_image, np.frombuffer(first.raw, dtype=np.uint8))
    np.testing.assert_array_equal(first_image, [[[1, 2, 3]]])
    np.testing.assert_array_equal(second_image, [[[4, 5, 6]]])
