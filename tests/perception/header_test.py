import cv2
import numpy as np
import pytest

from src.perception.header import find_header_line
from src.perception.tooltip import SHORT_SEPARATOR_TEMPLATES, SHORT_SEPARATOR_THRESHOLD
from src.settings import BASE_DIR
from src.tools.replay.common import game_resolution


@pytest.mark.parametrize("channels", [3, 4])
def test_sampled_stroke_requires_the_full_divider(channels):
    with game_resolution("3840x2036"):
        image = cv2.imread(str(BASE_DIR / "tests/assets/ui/tooltip_distilled_fear_2036p.webp"))
        assert image is not None
        if channels == 4:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
        name = SHORT_SEPARATOR_TEMPLATES[0]
        line = find_header_line(image, 22, name, SHORT_SEPARATOR_THRESHOLD)
        assert line is not None
        x, y, width, height = line.region
        partial = np.zeros_like(image)
        stroke = np.s_[y : y + height, x + width // 8 : x + 3 * width // 4]
        partial[stroke] = image[stroke]
        assert find_header_line(partial, 22, name, SHORT_SEPARATOR_THRESHOLD) is None
