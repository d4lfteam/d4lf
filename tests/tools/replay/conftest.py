from typing import TYPE_CHECKING

import cv2
import numpy as np
import pytest

if TYPE_CHECKING:
    from pathlib import Path


class ReplayImage:
    def __init__(self, directory: Path) -> None:
        self.path = directory / "source.png"
        self.write(400, 500)

    def write(self, height: int, width: int) -> None:
        cv2.imwrite(str(self.path), np.zeros((height, width, 3), dtype=np.uint8))

    def output(self, suffix: str) -> np.ndarray:
        image = cv2.imread(str(self.path.with_name(f"source_{suffix}.png")))
        assert image is not None
        return image


@pytest.fixture
def replay_image(tmp_path) -> ReplayImage:
    return ReplayImage(tmp_path)
