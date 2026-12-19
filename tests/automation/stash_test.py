import cv2

from src.automation import Stash
from src.perception import update_window_position
from src.settings import BASE_DIR

BASE_PATH = BASE_DIR / "tests/assets/ui"


def test_stash_detects_open_chest() -> None:
    update_window_position(0, 0, 3440, 1440)
    image = cv2.imread(f"{BASE_PATH}/chest_open_1440p_wide.png")

    assert Stash().is_open(image)
