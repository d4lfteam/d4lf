import typing

import numpy as np

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture, MockType

from src.item import ASPECT_UPGRADES_LABEL, Affix, FilterResult, Item, MatchedFilter, SeasonalAttribute
from src.loot.highlighting.overlay import HighlightingVisionMode, draw_text
from src.loot.highlighting.pipeline import FilterEvaluation, FilterOutcome, RenderCommand
from src.perception import LocatedMarker, LocatorResult
from src.settings import get_settings

ITEM = Item(name="helm")


def _overlay(root: MockType, canvas: MockType, item: Item | None = ITEM) -> HighlightingVisionMode:
    overlay = HighlightingVisionMode(root, canvas, 4, (0, 0), np.array([[0, 0]]), np.array([[0, 0]]))
    overlay.current_item = item
    return overlay


def test_match_command_places_reliable_affix_markers(monkeypatch, mocker: MockerFixture) -> None:
    monkeypatch.setattr("src.loot.highlighting.overlay.draw_text", lambda *_args: 1)
    root, canvas = mocker.Mock(), mocker.Mock()
    overlay = _overlay(root, canvas)

    overlay.draw(
        RenderCommand(
            ITEM,
            (10, 20, 100, 200),
            FilterEvaluation(FilterOutcome.MATCH, FilterResult(keep=True, matched=[MatchedFilter("Build")])),
            LocatorResult([LocatedMarker("affix", 0, (30, 40), 0.99)], reliable=True),
        )
    )

    canvas.create_rectangle.assert_any_call(34, 44, 46, 56, fill="#23fc5d")
    root.geometry.assert_called_with("120x250+0+10")


def test_match_command_shows_missing_affixes_in_one_line_under_their_profile(
    monkeypatch, mocker: MockerFixture
) -> None:
    mocker.patch.object(get_settings().advanced_options, "max_missing_affixes_shown", 10)
    drawn: list[tuple[str, str]] = []

    def _record_text(_canvas: MockType, text: str, color: str, text_y: int, _center: int) -> int:
        drawn.append((text, color))
        return text_y - 1

    monkeypatch.setattr("src.loot.highlighting.overlay.draw_text", _record_text)
    root, canvas = mocker.Mock(), mocker.Mock()
    overlay = _overlay(root, canvas)

    overlay.draw(
        RenderCommand(
            ITEM,
            (10, 20, 100, 200),
            FilterEvaluation(
                FilterOutcome.MATCH,
                FilterResult(
                    keep=True,
                    matched=[
                        MatchedFilter(
                            "Build.Helm", [Affix(name="armor")], missing_affixes=["maximum_life", "dexterity"]
                        ),
                        MatchedFilter("Other.Helm", [Affix(name="armor")]),
                    ],
                ),
            ),
        )
    )

    assert list(reversed(drawn)) == [
        ("Build.Helm", "#23fc5d"),
        ("missing: maximum_life, dexterity", "#8b2e2e"),
        ("Other.Helm", "#23fc5d"),
    ]


def test_ignored_sanctified_item_is_outlined_with_unsupported_note(monkeypatch, mocker: MockerFixture) -> None:
    drawn: list[str] = []
    monkeypatch.setattr("src.loot.highlighting.overlay.draw_text", lambda _canvas, text, *_args: drawn.append(text))
    item = Item(name="helm", seasonal_attribute=SeasonalAttribute.sanctified)

    _overlay(mocker.Mock(), mocker.Mock(), item).draw(RenderCommand(item, (0, 0, 10, 10)))

    assert drawn == ["Sanctified (Not Supported)"]


def test_no_match_command_draws_no_match_border(mocker: MockerFixture) -> None:
    mocker.patch.object(get_settings().general, "colorblind_mode", False)
    canvas = mocker.Mock()
    overlay = _overlay(mocker.Mock(), canvas)
    evaluation = FilterEvaluation(FilterOutcome.NO_MATCH, FilterResult(keep=False, matched=[]))

    overlay.draw(RenderCommand(ITEM, (10, 20, 100, 200), evaluation))

    canvas.create_rectangle.assert_any_call(0, 0, 120, 8, outline="", fill="#fc2323")


def test_codex_upgrade_command_draws_upgrade_border_and_label(mocker: MockerFixture) -> None:
    mocker.patch.object(get_settings().general, "colorblind_mode", False)
    render_text = mocker.patch("src.loot.highlighting.overlay.draw_text")
    canvas = mocker.Mock()
    overlay = _overlay(mocker.Mock(), canvas)
    result = FilterResult(keep=True, matched=[MatchedFilter(ASPECT_UPGRADES_LABEL, aspect_match=True)])
    evaluation = FilterEvaluation(FilterOutcome.CODEX_UPGRADE, result)

    overlay.draw(RenderCommand(ITEM, (10, 20, 100, 200), evaluation))

    canvas.create_rectangle.assert_any_call(0, 0, 120, 8, outline="", fill="#fca503")
    render_text.assert_called_once_with(canvas, "Codex Upgrade", "#fca503", 250, 60)


def test_command_for_stale_item_is_skipped(monkeypatch, mocker: MockerFixture) -> None:
    reset_canvas = mocker.Mock()
    monkeypatch.setattr("src.loot.highlighting.overlay.reset_canvas", reset_canvas)
    root, canvas = mocker.Mock(), mocker.Mock()
    overlay = _overlay(root, canvas, Item(name="boots"))

    overlay.draw(RenderCommand(ITEM, (0, 0, 10, 10), FilterEvaluation(FilterOutcome.NO_MATCH, FilterResult(False, []))))

    reset_canvas.assert_not_called()
    canvas.create_rectangle.assert_not_called()


def test_clear_sets_done_event_once_canvas_is_cleared(monkeypatch, mocker: MockerFixture) -> None:
    reset_canvas = mocker.Mock()
    monkeypatch.setattr("src.loot.highlighting.overlay.reset_canvas", reset_canvas)
    root, canvas = mocker.Mock(), mocker.Mock()
    overlay = _overlay(root, canvas)

    done = overlay.clear()
    assert not done.is_set()
    overlay.draw_from_queue()

    reset_canvas.assert_called_once_with(root, canvas)
    assert done.is_set()


def test_on_tts_delegates_to_worker(mocker: MockerFixture) -> None:
    overlay = _overlay(mocker.Mock(), mocker.Mock())
    overlay.worker = mocker.Mock()

    overlay.on_tts(["line"])

    overlay.worker.on_tts.assert_called_once_with(["line"])


def test_on_stop_clears_overlay_and_stops_worker(monkeypatch, mocker: MockerFixture) -> None:
    overlay = _overlay(mocker.Mock(), mocker.Mock())
    overlay.worker = mocker.Mock()
    clear = mocker.Mock()
    monkeypatch.setattr(overlay, "clear", clear)

    overlay.on_stop()

    clear.assert_called_once_with()
    overlay.worker.stop.assert_called_once_with()


def test_overlay_window_starts_hidden(mocker: MockerFixture) -> None:
    root = mocker.Mock()

    HighlightingVisionMode(root, mocker.Mock(), 4, (0, 0), np.array([[0, 0]]), np.array([[0, 0]]))

    root.geometry.assert_called_once_with("0x0+0+0")


def test_draw_text_positions_background_and_next_label_from_rendered_bounds(monkeypatch, mocker: MockerFixture) -> None:
    font = mocker.Mock()
    font.measure.side_effect = lambda text: 9 * len(text)
    monkeypatch.setattr("src.loot.highlighting.overlay.Font", mocker.Mock(return_value=font))
    monkeypatch.setattr(
        "src.loot.highlighting.overlay.get_ui_coordinates",
        mocker.Mock(return_value=mocker.Mock(pos=mocker.Mock(window_dimensions=(1920, 1080)))),
    )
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


def test_signal_bands_preserve_stipple_boundaries(mocker: MockerFixture) -> None:
    canvas = mocker.Mock()
    _overlay(mocker.Mock(), canvas)._draw_signal_rect(500, "green")
    bars = canvas.create_rectangle.call_args_list[1:]
    assert len(bars) == 8
    assert [(call.args[1], call.args[3], call.kwargs["stipple"]) for call in bars[::2]] == [
        (0, 152, ""),
        (152, 162, "gray75"),
        (162, 182, "gray50"),
        (182, 200, "gray12"),
    ]


def test_highlighting_tracks_window_movement_and_resize(mocker):
    overlay = _overlay(mocker.Mock(), mocker.Mock())
    mocker.patch.object(overlay.worker, "on_tts")
    mocker.patch(
        "src.perception.game_window_roi", return_value={"left": -2100, "top": 65, "width": 1920, "height": 1080}
    )
    overlay.on_tts(["line"])
    assert overlay.screen_offset == (-2100, 65)
    assert overlay.thick == 5
