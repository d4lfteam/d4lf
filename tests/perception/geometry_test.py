import cv2
import numpy as np
import pytest

from src.automation import SlotGrid
from src.game_data import ItemType
from src.item import Affix, Aspect, Item
from src.perception import (
    LocatedMarker,
    LocatorDiagnostics,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    locate_affix_markers,
    tooltip_region,
)
from src.tools.benchmark import DATA, UI_ASSETS, cases, read
from src.tools.replay.common import game_resolution


@pytest.mark.parametrize(
    ("height", "name", "slot", "expected"),
    [
        (720, "legendary", 47, [(11, 202), (11, 238), (11, 275), (11, 311), (10, 348)]),
        (1080, "rare", 13, [(17, 189), (17, 218), (17, 271), (17, 325)]),
    ],
)
def test_native_tooltips_exclude_weapon_stats_sockets_and_comparisons(height, name, slot, expected):
    with game_resolution(f"{height * 16 // 9}x{height}"):
        anchor = SlotGrid.STASH.centers()[slot]
        frame = read(UI_ASSETS / f"tooltip_{name}_{height}p.webp")
        detection = find_descr_with_diagnostics(frame, anchor, tooltip_region(anchor)[0])
    assert detection.cropped_descr is not None
    rows = [Affix(name=str(index)) for index in range(4)]
    aspect = Aspect(name="power") if name == "legendary" else None
    result = locate_affix_markers(
        tooltip_image=detection.cropped_descr,
        item=Item(affixes=rows, aspect=aspect),
        matched_affixes=rows,
        aspect_matched=aspect is not None,
        short_separator_match=get_separator_match_in_crop(detection),
    )
    assert result.reliable
    assert np.allclose([marker.center for marker in result.markers], expected, atol=1)


@pytest.mark.parametrize("name", ["stash25", "gear28", "gear37", "pack47", "pack51", "pack57"])
@pytest.mark.parametrize(("scale", "gamma"), [(0.5, 1.35), (2 / 3, 0.7), (1, 1)])
def test_resized_tooltips_keep_tts_order(name, scale, gamma):
    case = next(case for case in cases() if case.name == name)
    x, y, width, height = case.crop
    x -= case.corner[0]
    y -= case.corner[1]
    image = read(DATA / f"{name}.webp")[y : y + height, x : x + width]
    resized = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    image = cv2.LUT(resized, np.uint8(255 * (np.arange(256) / 255) ** gamma))
    rows = [Affix(name="life") for _ in case.bullets]
    aspect = Aspect(name="power") if case.aspect else None
    item = Item(inherent=rows[: case.inherent], affixes=rows[case.inherent :], aspect=aspect)
    result = locate_affix_markers(
        tooltip_image=image, item=item, matched_affixes=[rows[1]], aspect_matched=bool(aspect)
    )
    assert result.reliable
    assert result.markers[0].index == 1
    expected = [case.bullets[1], case.aspect] if case.aspect else [case.bullets[1]]
    assert np.allclose([marker.center for marker in result.markers], np.array(expected) * scale, atol=2)


def test_aspect_only_uses_the_row_after_the_affixes():
    image = np.zeros((600, 720, 3), np.uint8)
    image[200:202, :320] = 90
    image[300:316, 24:40] = 150
    image[400:416, 24:40] = 150
    item = Item(affixes=[Affix(name="life")], aspect=Aspect(name="power"))
    result = locate_affix_markers(tooltip_image=image, item=item, matched_affixes=[], aspect_matched=True)
    assert result.markers == [LocatedMarker("aspect", 0, (32, 408))]


@pytest.mark.parametrize("count", [1, 3])
def test_row_count_mismatch_suppresses_markers(count):
    image = np.zeros((600, 720, 3), np.uint8)
    image[200:202, :320] = 90
    image[300:316, 24:40] = 150
    image[400:416, 24:40] = 150
    rows = [Affix(name=str(index)) for index in range(count)]
    diagnostics = LocatorDiagnostics()
    result = locate_affix_markers(
        tooltip_image=image, item=Item(affixes=rows), matched_affixes=rows, diagnostics=diagnostics
    )
    assert not result.reliable
    assert not result.markers
    assert diagnostics.failure_reason == "row_count_mismatch"


def test_no_matches_need_no_image_analysis():
    result = locate_affix_markers(tooltip_image=np.empty(0), item=Item(), matched_affixes=[])
    assert result.reliable
    assert not result.markers


def test_seal_charm_slot_is_wider_than_an_affix():
    image = np.zeros((600, 720, 3), np.uint8)
    image[200:202, :320] = 90
    cv2.circle(image, (32, 300), 19, (0, 100, 150), -1)
    image[350:352, :] = 90
    image[400:416, 24:40] = 150
    slot = Affix(name="charm_slot")
    life = Affix(name="life")
    item = Item(item_type=ItemType.HoradricSeal, inherent=[slot], affixes=[life])
    result = locate_affix_markers(tooltip_image=image, item=item, matched_affixes=[life])
    assert result.markers == [LocatedMarker("affix", 1, (32, 408))]
