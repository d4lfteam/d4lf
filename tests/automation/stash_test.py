from queue import Empty

import cv2
import numpy as np
import pytest

from src.automation import ItemSlot, Stash
from src.automation import stash as stash_module
from src.automation.stash import selected_tab
from src.item import Item
from src.perception import update_window_position
from src.settings import BASE_DIR

BASE_PATH = BASE_DIR / "tests/assets/ui"


def test_stash_detects_open_chest() -> None:
    update_window_position(0, 0, 3440, 1440)
    image = cv2.imread(f"{BASE_PATH}/chest_open_1440p_wide.png")
    assert image is not None

    stash = Stash()
    assert stash.is_open(image)
    assert stash.is_open(image)
    assert not stash.is_open(np.zeros_like(image))
    assert stash.is_open(np.roll(image, 6, axis=1))


def test_detect_each_selected_tab_and_reject_ambiguous_selection():
    image = cv2.imread(str(BASE_PATH / "stash_tabs_1080p.webp"))
    assert image is not None
    tabs = np.split(image, 7)
    assert [selected_tab(strip, 7) for strip in tabs] == list(range(7))
    assert selected_tab(np.zeros_like(tabs[0]), 7) is None
    mixed = tabs[0].copy()
    mixed[:, 230:] = tabs[6][:, 230:]
    assert selected_tab(mixed, 7) is None


def test_six_tabs_use_strict_red_thresholds_and_unequal_widths():
    strip = np.zeros((10, 62, 4), np.uint8)
    strip[:, :, 2] = 60
    strip[:3, 52:, 2] = 61
    assert selected_tab(strip, 6) is None
    strip[3, 52, 2] = 61
    assert selected_tab(strip, 6) == 5


def test_switch_skips_selected_tab_and_waits_for_slow_render(mocker):
    stash = Stash()
    mocker.patch.object(stash_module, "is_window_foreground", return_value=True)
    mouse = mocker.patch.object(stash_module, "Mouse")
    tabs = mocker.patch.object(stash, "active_tab", side_effect=[0, 0, 0, None, 1])
    mocker.patch.object(stash_module.time, "sleep")
    assert stash.switch_to_tab(0)
    mouse.move_direct.assert_not_called()
    assert stash.switch_to_tab(1)
    mouse.click.assert_called_once_with("left")
    assert tabs.call_count == 5


def test_tab_timeout_prevents_work_on_previous_tab(mocker):
    stash = Stash()
    mocker.patch.object(stash_module, "is_window_foreground", return_value=True)
    mocker.patch.object(stash_module, "Mouse")
    mocker.patch.object(stash, "active_tab", return_value=0)
    clock = mocker.patch.object(stash_module, "time")
    clock.monotonic.side_effect = [0, 0.5, 2]
    assert not stash.switch_to_tab(1)


def test_read_slot_requires_matching_fresh_messages(mocker):
    stash = Stash()
    mocker.patch.object(stash_module, "is_window_foreground", return_value=True)
    mocker.patch.object(stash_module.time, "sleep")
    mouse = mocker.patch.object(stash_module, "Mouse")
    mouse.at.return_value = True
    publisher = stash_module.Publisher()
    slot = ItemSlot(center=(100, 200))

    def move(x, y):
        if (x, y) == slot.center:
            publisher.publish_item(["HELM"])

    mocker.patch.object(stash_module, "window_to_monitor", side_effect=lambda p: p)
    mocker.patch.object(stash_module, "abs_window_to_monitor", side_effect=lambda p: p)
    mouse.move_direct.side_effect = move
    helm = Item(name="helm")
    parse = mocker.patch.object(stash_module, "parse_item_text", return_value=helm)
    assert stash.read_slot(slot) == helm
    assert parse.call_count == 2
    parse.side_effect = [helm, Item(name="boots")]
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    mouse.at.return_value = False
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    mouse.click.assert_not_called()


def test_missed_hover_retries_once_without_using_previous_item(mocker):
    stash = Stash()
    mocker.patch.object(stash_module, "is_window_foreground", return_value=True)
    mocker.patch.object(stash_module.time, "sleep")
    mocker.patch.object(stash_module, "abs_window_to_monitor", side_effect=lambda p: p)
    mocker.patch.object(stash_module, "window_to_monitor", side_effect=lambda p: p)
    mouse = mocker.patch.object(stash_module, "Mouse")
    mouse.at.return_value = True
    helm = Item(name="helm")
    wait = mocker.patch.object(stash, "_wait_for_item", side_effect=[helm, Empty, helm])
    slot = ItemSlot(center=(100, 200))
    assert stash.read_slot(slot) == helm
    assert wait.call_count == 3
    wait.side_effect = [Empty, Empty]
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    assert wait.call_count == 5
