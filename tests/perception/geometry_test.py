from pathlib import Path

import cv2
import numpy as np
import pytest

from src.item import Affix, Aspect, Item
from src.perception import geometry
from src.perception.geometry import (
    _AFFIX_BULLET_TEMPLATE_REFS,
    _ASPECT_BULLET_TEMPLATE_REFS,
    _LONG_SEPARATOR_TEMPLATE_REFS,
    BulletSearchTrace,
    find_bullets_for_templates,
    locate_affix_markers,
    locate_affix_markers_with_diagnostics,
)
from src.perception.matching import SearchResult, TemplateMatch
from src.settings import get_ui_coordinates
from src.tools.replay.common import game_resolution

TEMPLATE_DIR = Path(__file__).parents[2] / "assets" / "templates" / "item_descr"
ASPECT_BULLET_PREFIXES = ("legendary_bullet_point", "mythic_bullet_point", "unique_bullet_point")
IMAGE = np.zeros((400, 100, 3), dtype=np.uint8)
LIFE = Affix(name="life")
ARMOR = Affix(name="armor")


def _make_tm(name: str, center: tuple[int, int], score: float = 0.9) -> TemplateMatch:
    return TemplateMatch(name=name, center=center, region=[center[0] - 4, center[1] - 4, 8, 8], score=score)


SHORT_SEPARATOR = _make_tm("item_seperator_short_rare", (50, 40))
LONG_SEPARATORS = [_make_tm("item_seperator_long_rare", (50, y)) for y in (180, 300)]
BULLET = _make_tm("affix_bullet_point_1", (10, 60))


@pytest.fixture(autouse=True)
def _tooltip_fixture_resolution():
    with game_resolution("3840x2160"):
        yield


@pytest.fixture
def template_search(mocker):
    return mocker.patch.object(geometry, "search")


def _found(*matches: TemplateMatch) -> SearchResult:
    return SearchResult(list(matches))


def _realistic_tooltip_image() -> np.ndarray:
    image = np.zeros((600, 500, 3), dtype=np.uint8)
    for name, x, y in (
        ("item_seperator_short_rare", 0, 100),
        ("affix_bullet_point_1", 10, 150),
        ("affix_bullet_point_1", 10, 190),
        ("legendary_bullet_point", 10, 250),
    ):
        pixels = cv2.imread(str(TEMPLATE_DIR / f"{name}.png"))
        assert pixels is not None
        image[y : y + pixels.shape[0], x : x + pixels.shape[1]] = pixels
    return image


def test_locator_skips_template_matching_when_nothing_matched(template_search) -> None:
    result = locate_affix_markers(tooltip_image=IMAGE, item=Item(), matched_affixes=[])

    assert result.reliable
    assert result.markers == []
    template_search.assert_not_called()


def test_locates_affixes_and_aspect_in_a_tooltip_image() -> None:
    item = Item(affixes=[LIFE, ARMOR], aspect=Aspect(name="test"))
    located = locate_affix_markers_with_diagnostics(
        tooltip_image=_realistic_tooltip_image(), item=item, matched_affixes=[LIFE, ARMOR], aspect_matched=True
    )
    diagnostics = located.diagnostics

    assert located.result.reliable
    assert [(marker.kind, marker.index) for marker in located.result.markers] == [
        ("affix", 0),
        ("affix", 1),
        ("aspect", 0),
    ]
    assert diagnostics.separator is not None
    assert diagnostics.separator.name == "item_seperator_short_rare"
    assert diagnostics.separator.region == [0, 100, 359, 22]
    assert diagnostics.affix_bullets is not None
    assert len(diagnostics.affix_bullets.raw) >= 2
    for match in diagnostics.affix_bullets.raw:
        assert match.name.startswith("affix_bullet_point")
        assert match.score >= 0.8
    assert diagnostics.aspect_bullets is not None
    aspect_match = diagnostics.aspect_bullets.accepted[0]
    assert aspect_match.name.startswith("legendary_bullet_point")
    assert aspect_match.center[1] == 260
    assert aspect_match.score >= 0.8
    assert diagnostics.failure_reason is None
    assert diagnostics.selected_markers == located.result.markers


def test_supplied_short_separator_is_reused_and_long_separator_limits_affix_search(template_search) -> None:
    template_search.side_effect = [_found(LONG_SEPARATORS[0]), _found(BULLET)]

    result = locate_affix_markers(
        tooltip_image=IMAGE,
        item=Item(affixes=[LIFE]),
        matched_affixes=[LIFE, LIFE],
        short_separator_match=SHORT_SEPARATOR,
    )

    assert result.reliable
    assert [(marker.kind, marker.index) for marker in result.markers] == [("affix", 0)]
    _, top, _, height = template_search.call_args.args[2].roi
    assert (top, top + height) == (SHORT_SEPARATOR.center[1], LONG_SEPARATORS[0].region[1])


def test_missing_separator_is_reported(template_search) -> None:
    template_search.return_value = _found()

    located = locate_affix_markers_with_diagnostics(
        tooltip_image=IMAGE, item=Item(affixes=[LIFE]), matched_affixes=[LIFE]
    )

    assert not located.result.reliable
    assert located.result.markers == []
    assert located.diagnostics.failure_reason == "missing_separator"
    assert located.diagnostics.separator is None


def test_insufficient_affix_rows_are_reported(template_search) -> None:
    template_search.side_effect = [_found(SHORT_SEPARATOR), _found(), _found(BULLET), _found(BULLET)]

    located = locate_affix_markers_with_diagnostics(
        tooltip_image=IMAGE, item=Item(affixes=[LIFE, ARMOR]), matched_affixes=[LIFE, ARMOR]
    )

    assert not located.result.reliable
    assert located.diagnostics.failure_reason == "insufficient_affix_rows"
    assert located.diagnostics.affix_bullets is not None
    assert len(located.diagnostics.affix_bullets.accepted) == 1


def test_inherent_rows_use_the_second_long_separator_and_only_mark_the_matched_object(template_search) -> None:
    bullets = [_make_tm("affix_bullet_point_1", (10, y)) for y in (60, 90, 120, 150)]
    template_search.side_effect = [_found(SHORT_SEPARATOR), _found(*LONG_SEPARATORS), _found(*bullets)]
    affixes = [Affix(name="same"), Affix(name="same"), Affix(name="other")]

    located = locate_affix_markers_with_diagnostics(
        tooltip_image=IMAGE,
        item=Item(inherent=[Affix(name="charm_slot")], affixes=affixes),
        matched_affixes=[affixes[1]],
    )

    assert located.result.reliable
    assert [(marker.kind, marker.index) for marker in located.result.markers] == [("affix", 2)]
    assert located.diagnostics.long_separator == LONG_SEPARATORS[1]
    _, top, _, height = template_search.call_args.args[2].roi
    assert top + height == LONG_SEPARATORS[1].region[1]


def test_missing_aspect_marker_is_reported(template_search) -> None:
    template_search.side_effect = [_found(SHORT_SEPARATOR), _found(), _found(BULLET), _found(), _found()]

    located = locate_affix_markers_with_diagnostics(
        tooltip_image=IMAGE,
        item=Item(affixes=[LIFE], aspect=Aspect(name="test")),
        matched_affixes=[LIFE],
        aspect_matched=True,
    )

    assert not located.result.reliable
    assert located.result.markers == []
    assert located.diagnostics.failure_reason == "missing_aspect_marker"
    assert located.diagnostics.aspect_bullets == BulletSearchTrace()


def test_trace_preserves_filter_stages(template_search) -> None:
    duplicate = _make_tm("affix_bullet_point_1_medium", (10, 61), score=0.85)
    outlier = _make_tm("affix_bullet_point_2", (80, 62), score=0.88)
    template_search.return_value = _found(BULLET, duplicate, outlier)

    trace = find_bullets_for_templates(IMAGE, SHORT_SEPARATOR, ["affix_bullet_point_1"], expected_count=1)

    assert trace == BulletSearchTrace([BULLET, duplicate, outlier], [outlier], [duplicate], [BULLET])


def test_partial_bullet_search_retries_full_width_and_orders_rows(mocker) -> None:
    image = np.zeros((200, 180, 3), dtype=np.uint8)
    bullet = get_ui_coordinates().templates["affix_bullet_point_1"].img_bgr
    assert bullet is not None
    image[60:80, 62:82] = bullet
    image[110:130, 44:64] = bullet
    search = mocker.spy(geometry, "search")

    rows = find_bullets_for_templates(image, SHORT_SEPARATOR, ["affix_bullet_point_1"], expected_count=2, max_y=160)

    assert [call.args[2].roi for call in search.call_args_list] == [(0, 40, 66, 120), (0, 40, 150, 120)]
    assert [match.center for match in search.spy_return_list[0].matches] == [(54, 120)]
    assert [row.center for row in rows.accepted] == [(72, 70), (54, 120)]


def test_locator_uses_all_available_templates() -> None:
    bullets = {
        path.stem for path in TEMPLATE_DIR.glob("*.png") if "bullet_point" in path.stem or "affix_bullet" in path.stem
    }
    aspects = {name for name in bullets if name.startswith(ASPECT_BULLET_PREFIXES)}

    assert set(_ASPECT_BULLET_TEMPLATE_REFS) == aspects
    assert set(_AFFIX_BULLET_TEMPLATE_REFS) == bullets - aspects
    assert set(_LONG_SEPARATOR_TEMPLATE_REFS) == {path.stem for path in TEMPLATE_DIR.glob("item_seperator_long_*.png")}
