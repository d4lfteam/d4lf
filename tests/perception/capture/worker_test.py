from threading import current_thread
from typing import TYPE_CHECKING

import numpy as np
import pytest

from src.perception.capture.worker import CaptureWorker

if TYPE_CHECKING:
    from src.perception.capture import WindowROI


def test_worker_prepares_device_before_admitting_grabs_and_reuses_it(mocker):
    factory = mocker.patch("src.perception.capture.worker._open_desktop")
    desktop = factory.return_value
    roi: WindowROI = {"top": 0, "left": -100, "width": 1, "height": 1}
    threads = []
    desktop.prepare.side_effect = lambda _: threads.append(current_thread())
    first = np.full((1, 1, 4), 9, dtype=np.uint8)
    second = first.copy()

    def grab(_roi):
        threads.append(current_thread())
        return first if len(threads) == 2 else second

    desktop.grab.side_effect = grab
    worker = CaptureWorker()
    try:
        worker.prepare(roi)
        assert worker.grab(roi) is first
        assert worker.grab(roi) is second
    finally:
        worker.close()
    factory.assert_called_once()
    assert threads[0] is threads[1] is threads[2]
    assert threads[0] is not current_thread()


def test_worker_recovers_after_display_mode_switch(mocker):
    lost, replacement = mocker.Mock(), mocker.Mock()
    lost.grab.side_effect = OSError("access lost")
    factory = mocker.patch("src.perception.capture.worker._open_desktop", side_effect=[lost, replacement])
    worker = CaptureWorker()
    try:
        assert worker.grab({"top": 0, "left": 0, "width": 1, "height": 1}) is replacement.grab.return_value
    finally:
        worker.close()
    assert factory.call_count == 2
    lost.suspend.assert_called_once()


def test_persistent_failure_does_not_return_old_pixels(mocker):
    factory = mocker.patch("src.perception.capture.worker._open_desktop")
    factory.return_value.grab.side_effect = OSError("display disconnected")
    worker = CaptureWorker()
    try:
        with pytest.raises(OSError, match="disconnected"):
            worker.grab({"top": 0, "left": 0, "width": 1, "height": 1})
    finally:
        worker.close()
    assert factory.call_count == 2
