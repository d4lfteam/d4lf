from threading import current_thread

import numpy as np
import pytest

from src.perception.capture import WindowROI
from src.perception.capture.worker import CaptureWorker

ROI = WindowROI(top=0, left=-100, width=1, height=1)


@pytest.fixture
def worker():
    worker = CaptureWorker(lambda: None)
    yield worker
    worker.close()


def test_worker_prepares_device_before_admitting_grabs_and_reuses_it(worker, mocker):
    factory = mocker.patch("src.perception.capture.worker._open_desktop")
    desktop = factory.return_value
    threads = []
    desktop.prepare.side_effect = lambda _: threads.append(current_thread())
    first = np.full((1, 1, 4), 9, dtype=np.uint8)
    second = first.copy()

    def grab(_roi):
        threads.append(current_thread())
        return first if len(threads) == 2 else second

    desktop.grab.side_effect = grab
    worker.prepare(ROI)
    assert worker.grab(ROI) is first
    assert worker.grab(ROI) is second
    factory.assert_called_once()
    assert threads[0] is threads[1] is threads[2]
    assert threads[0] is not current_thread()


def test_worker_recovers_after_display_mode_switch(worker, mocker):
    lost, replacement = mocker.Mock(), mocker.Mock()
    lost.grab.side_effect = OSError("access lost")
    factory = mocker.patch("src.perception.capture.worker._open_desktop", side_effect=[lost, replacement])
    assert worker.grab(ROI) is replacement.grab.return_value
    assert factory.call_count == 2
    lost.suspend.assert_called_once()


def test_persistent_failure_does_not_return_old_pixels(worker, mocker):
    factory = mocker.patch("src.perception.capture.worker._open_desktop")
    factory.return_value.grab.side_effect = OSError("display disconnected")
    with pytest.raises(OSError, match="disconnected"):
        worker.grab(ROI)
    assert factory.call_count == 2
