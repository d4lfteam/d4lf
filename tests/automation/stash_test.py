from queue import Empty

import cv2
import numpy as np
import pytest

from src.automation import ItemSlot, Stash
from src.automation import inventory as inventory_module
from src.automation import stash as stash_module
from src.automation.stash import selected_tab
from src.item import Item
from src.perception import update_window_position
from src.settings import BASE_DIR

BASE_PATH = BASE_DIR / "tests/assets/ui"


@pytest.fixture
def mouse(mocker):
    for module in (inventory_module, stash_module):
        mocker.patch.object(module, "is_window_foreground", return_value=True)
        mocker.patch.object(module, "window_to_monitor", side_effect=lambda p: p)
    mocker.patch.object(stash_module.time, "sleep")
    mocker.patch.object(inventory_module, "abs_window_to_monitor", side_effect=lambda p: p)
    mouse = mocker.patch.object(stash_module, "Mouse")
    mocker.patch.object(inventory_module, "Mouse", mouse)
    mouse.get_position.return_value = 100, 200
    return mouse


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


def test_switch_skips_selected_tab_and_waits_for_slow_render(mocker, mouse):
    stash = Stash()
    tabs = mocker.patch.object(stash, "active_tab", side_effect=[0, 0, 0, None, 1])
    assert stash.switch_to_tab(0)
    mouse.move_direct.assert_not_called()
    assert stash.switch_to_tab(1)
    mouse.click.assert_called_once_with("left")
    assert tabs.call_count == 5


def test_tab_timeout_prevents_work_on_previous_tab(mocker, mouse):
    stash = Stash()
    mocker.patch.object(stash, "active_tab", return_value=0)
    clock = mocker.patch.object(stash_module, "time")
    clock.monotonic.side_effect = [0, 0.5, 2]
    assert not stash.switch_to_tab(1)
    mouse.click.assert_called_once_with("left")


def test_read_slot_requires_matching_fresh_messages(mocker, mouse):
    stash = Stash()
    mouse.at.return_value = True
    publisher = inventory_module.tts_items
    slot = ItemSlot(center=(100, 200))

    messages = iter(["HELM", "HELM", "HELM", "HELM WITH EXTRA TEXT", "HELM", "BOOTS", "HELM"])

    def move(x, y):
        if (x, y) == slot.center:
            publisher.publish([next(messages)])

    mouse.move_direct.side_effect = move
    helm = Item(name="helm")
    parse = mocker.patch.object(inventory_module, "parse_item_text", return_value=helm)
    assert stash.read_slot(slot) == helm
    parse.assert_called_once_with(["HELM"])
    assert stash.read_slot(slot) == helm
    assert parse.call_count == 3
    parse.side_effect = [helm, Item(name="boots")]
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    mouse.at.return_value = False
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    mouse.click.assert_not_called()


def test_read_slot_leaves_the_pointer_alone_when_focus_is_lost_while_parsing(mocker, mouse):
    mouse.move_direct.side_effect = lambda *_: inventory_module.tts_items.publish(["RING"])

    def parse(_):
        mocker.patch.object(inventory_module, "is_window_foreground", return_value=False)
        return Item(name="ring")

    mocker.patch.object(inventory_module, "parse_item_text", side_effect=parse)

    with pytest.raises(InterruptedError):
        Stash().read_slot(ItemSlot(center=(100, 200)))

    mouse.move_direct.assert_called_once_with(100, 200)


def test_missed_hover_retries_once_without_using_previous_item(mocker, mouse):
    stash = Stash()
    mouse.at.return_value = True
    helm = Item(name="helm")
    mocker.patch.object(inventory_module, "parse_item_text", return_value=helm)
    wait = mocker.patch.object(stash, "_wait_for_item", side_effect=[["HELM"], Empty, ["HELM"]])
    slot = ItemSlot(center=(100, 200))
    assert stash.read_slot(slot) == helm
    assert wait.call_count == 3
    wait.side_effect = [Empty, Empty]
    with pytest.raises(InterruptedError):
        stash.read_slot(slot)
    assert wait.call_count == 5
