import typing

import pytest

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture

from src.item import ASPECT_UPGRADES_LABEL, Affix, FilterResult, Item, MatchedFilter, SeasonalAttribute
from src.loot.colors import FILTER_COLORS_DEFAULT
from src.loot.highlighting import overlay as overlay_module
from src.loot.highlighting.overlay import HighlightingVisionMode, draw_text
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.perception import LocatedMarker, LocatorResult
from src.settings import get_settings
from src.tools.replay.common import game_resolution

ITEM = Item(name="helm")
ROI = (10, 20, 100, 200)
COLORS = FILTER_COLORS_DEFAULT


@pytest.fixture(autouse=True)
def text(mocker: MockerFixture):
    mocker.patch.object(get_settings().advanced_options, "max_missing_affixes_shown", 10)
    mocker.patch.object(
        overlay_module.src.perception,
        "game_window_roi",
        return_value={"left": -2100, "top": 65, "width": 1920, "height": 1080},
    )
    with game_resolution("1920x1080"):
        yield mocker.patch.object(overlay_module, "draw_text", side_effect=lambda *args: args[3] - 1)


@pytest.fixture
def overlay(mocker: MockerFixture) -> HighlightingVisionMode:
    root = mocker.Mock()
    overlay = HighlightingVisionMode(root, mocker.Mock())
    root.geometry.assert_called_once_with("0x0+0+0")
    overlay.current_item = ITEM
    return overlay


def test_match_draws_markers_and_missing_affixes_under_their_profile(overlay, text) -> None:
    matched = [
        MatchedFilter("Build.Helm", [Affix(name="armor")], missing_affixes=["maximum_life", "dexterity"]),
        MatchedFilter("Other.Helm", [Affix(name="armor")], set_match=True),
    ]
    overlay.draw(
        RenderCommand(
            ITEM,
            ROI,
            FilterEvaluation(FilterOutcome.MATCH, FilterResult(keep=True, matched=matched)),
            LocatorResult([LocatedMarker("affix", 0, (30, 40), 0.99)], reliable=True),
        )
    )

    overlay.canvas.create_rectangle.assert_any_call(32, 42, 47, 57, fill=COLORS.matched)
    overlay.root.geometry.assert_called_with("120x250+-2100+75")
    assert [call.args[1:3] for call in reversed(text.call_args_list)] == [
        ("Build.Helm", COLORS.matched),
        ("missing: maximum_life, dexterity", COLORS.missing),
        ("Other.Helm (incl. Set)", COLORS.matched),
    ]


@pytest.mark.parametrize(
    ("evaluation", "attribute", "color", "labels"),
    [
        (None, None, COLORS.unhandled, []),
        (None, SeasonalAttribute.sanctified, COLORS.unhandled, ["Sanctified (Not Supported)"]),
        (FilterEvaluation(FilterOutcome.NO_MATCH, FilterResult()), None, COLORS.no_match, []),
        (
            FilterEvaluation(
                FilterOutcome.CODEX_UPGRADE, FilterResult(keep=True, matched=[MatchedFilter(ASPECT_UPGRADES_LABEL)])
            ),
            None,
            COLORS.codex_upgrade,
            ["Codex Upgrade"],
        ),
        (
            FilterEvaluation(
                FilterOutcome.CODEX_UPGRADE, FilterResult(keep=True, matched=[MatchedFilter("Build.AspectUpgrades")])
            ),
            None,
            COLORS.codex_upgrade,
            ["Build.AspectUpgrades"],
        ),
    ],
)
def test_outcome_sets_border_color_and_label(overlay, text, evaluation, attribute, color, labels) -> None:
    item = overlay.current_item = Item(name="helm", seasonal_attribute=attribute)

    overlay.draw(RenderCommand(item, ROI, evaluation))

    overlay.canvas.create_rectangle.assert_any_call(0, 0, 120, 10, outline="", fill=color)
    assert [call.args[1:] for call in text.call_args_list] == [(label, color, 250, 60) for label in labels]


def test_command_for_stale_item_is_skipped(overlay) -> None:
    overlay.current_item = Item(name="boots")

    overlay.draw(RenderCommand(ITEM, ROI, FilterEvaluation(FilterOutcome.NO_MATCH, FilterResult())))

    overlay.canvas.delete.assert_not_called()
    overlay.canvas.create_rectangle.assert_not_called()


def test_stop_clears_canvas_and_worker(overlay, mocker: MockerFixture) -> None:
    stop = mocker.patch.object(overlay.worker, "stop")
    overlay.on_stop()
    stop.assert_called_once_with()

    done = overlay.clear()
    assert not done.is_set()
    overlay.draw_from_queue()
    assert overlay.canvas.delete.call_args_list == [mocker.call("all")] * 2
    assert done.is_set()


def test_on_tts_delegates_to_worker(overlay, mocker: MockerFixture) -> None:
    on_tts = mocker.patch.object(overlay.worker, "on_tts")
    overlay.on_tts(["line"])
    on_tts.assert_called_once_with(["line"])


def test_draw_text_positions_background_and_next_label_from_rendered_bounds(mocker: MockerFixture) -> None:
    font = mocker.patch.object(overlay_module, "Font").return_value
    font.measure.side_effect = lambda text: 9 * len(text)
    canvas = mocker.Mock()
    canvas.create_text.return_value = "text"
    canvas.create_rectangle.return_value = "background"
    canvas.bbox.return_value = (10, 400, 420, 451)

    next_text_y = draw_text(
        canvas, "missing: cooldown_reduction, critical_strike_chance, resource_cost_reduction", "#fff", 456, 216
    )

    canvas.bbox.assert_called_once_with("text")
    canvas.create_rectangle.assert_called_once_with(10, 400, 420, 451, fill="#111111", outline="")
    canvas.tag_lower.assert_called_once_with("background", "text")
    assert next_text_y == 400


def test_signal_bands_preserve_stipple_boundaries(overlay) -> None:
    overlay._draw_signal_rect(500, "green")
    bars = overlay.canvas.create_rectangle.call_args_list[1:]
    assert len(bars) == 8
    assert [(call.args[1], call.args[3], call.kwargs["stipple"]) for call in bars[::2]] == [
        (0, 152, ""),
        (152, 162, "gray75"),
        (162, 182, "gray50"),
        (182, 200, "gray12"),
    ]
