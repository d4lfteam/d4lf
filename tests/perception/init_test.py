import sys

import pytest

from src import perception
from src.game_data import ItemType


def test_parse_boss_key_preserves_name_and_type() -> None:
    item = perception.parse_item_text(["MALIGNANT HEART", "Legendary Boss Key"])

    assert item is not None
    assert item.original_name == "MALIGNANT HEART"
    assert item.item_type == ItemType.LairBossKey


@pytest.mark.skipif(sys.platform == "win32", reason="No-op adapter is selected on non-Windows only")
def test_start_connection_is_safe_without_windows_tts() -> None:
    perception.start_connection()

    assert perception.is_connected() is False
