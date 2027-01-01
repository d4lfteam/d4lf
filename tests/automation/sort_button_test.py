import cv2
import pytest

from src.automation.sort_button import has_sort_button
from src.settings import BASE_DIR


@pytest.mark.parametrize("scale", [0.9, 1.0, 1.1])
def test_hovered_sort_button(scale):
    panel = cv2.imread(str(BASE_DIR / "tests/assets/ui/sort_hover_2036p.webp"))
    assert panel is not None
    image = cv2.warpAffine(panel, cv2.getRotationMatrix2D((58, 53), 0, scale), panel.shape[1::-1])
    assert has_sort_button(image)
    assert not has_sort_button(cv2.flip(image, 1))
