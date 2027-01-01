from queue import Empty

import cv2
import numpy as np
import pytest
from d4lf_pixels import red_counts

from src.automation import ItemSlot, Stash
from src.automation import inventory as inventory_module
from src.automation import stash as stash_module
from src.automation.stash import selected_tab
from src.item import Item
from src.perception import crop, update_window_position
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


@pytest.mark.parametrize(
    ("name", "tab_count", "tab"),
    [
        ("inventory", 7, 0),
        ("inventory_keys", 7, 2),
        ("stash_tooltip", 7, 0),
        ("stash_town", 7, None),
        ("stash_vendor", 7, None),
        ("stash_blacksmith", 6, None),
    ],
)
@pytest.mark.parametrize("resolution", [(1280, 720), (1920, 1080), (3440, 1440), (5120, 1440), (3840, 2036)])
def test_open_stash_is_told_apart_from_other_red_screens(mocker, resolution, name, tab_count, tab) -> None:
    screen = cv2.imread(str(BASE_PATH / f"{name}_2036p.webp"))
    assert screen is not None
    width, height = resolution
    update_window_position(0, 0, width, height)
    scale = height / len(screen)
    frame = cv2.resize(screen, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    black_bar = max(0, width - 3 * height) // 2
    frame = cv2.copyMakeBorder(frame, 0, 0, black_bar, 0, cv2.BORDER_CONSTANT)
    for module in (inventory_module, stash_module):
        mocker.patch.object(module, "capture", side_effect=lambda *, region, **_: crop(frame, region))
    mocker.patch.object(stash_module.get_settings().general, "max_stash_tabs", tab_count)
    assert Stash().active_tab() == tab
    assert Stash().is_open() == (tab is not None)
    x, y, w, h = inventory_module.named_region(f"tab_slots_{tab_count}")
    assert selected_tab(crop(frame, (x, y, w, h)), tab_count) is not None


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


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("count", [6, 7])
def test_tab_counts_match_opencv_on_strided_pixels(channels, count):
    strip = np.random.default_rng(42).integers(0, 256, (30, 168, channels), dtype=np.uint8)[:, 1:166]
    strip.flags.writeable = False
    red = cv2.subtract(cv2.extractChannel(strip, 2), cv2.extractChannel(strip, 0))
    expected = [np.count_nonzero(part > 60) for part in np.array_split(red, count, axis=1)]
    np.testing.assert_array_equal(red_counts(strip, count, 60), expected)
