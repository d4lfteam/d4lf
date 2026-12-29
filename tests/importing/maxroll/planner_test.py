import json
from typing import TYPE_CHECKING

import pytest

from src.importing.maxroll.planner import (
    BUILD_GUIDE_BASE_URL,
    GAME_DATA_URL,
    GAME_NAMES_URL,
    PLANNER_API_BASE_URL,
    PLANNER_BASE_URL,
    MaxrollError,
    load_game_data,
    load_planner,
)

if TYPE_CHECKING:
    from src.type_aliases import JsonValue

DOCUMENT = {
    "name": "Build",
    "class": "Druid",
    "season": 14,
    "data": json.dumps({"profiles": [{"hidden": True}, {}, {}, {}], "items": {}, "activeProfile": 2}),
}


def _serve(mocker, responses: dict[str, JsonValue]) -> None:
    mocker.patch(
        "src.importing.maxroll.planner.get_with_retry",
        side_effect=lambda url: mocker.Mock(text=responses[url], **{"json.return_value": responses[url]}),
    )


def test_planner_with_nonnumeric_fragment_uses_active_profile(mocker) -> None:
    _serve(mocker, {f"{PLANNER_API_BASE_URL}test-profile": DOCUMENT})

    planner = load_planner(f"{PLANNER_BASE_URL}test-profile#paperdoll=3,2,1")

    assert (planner.name, planner.class_name, planner.season) == ("Build", "Druid", "14")
    assert planner.profile_index == 2


def test_guide_resolves_planner_and_numeric_fragment_counts_visible_profiles(mocker) -> None:
    script = f'window.__remixContext = {{"url": "{PLANNER_BASE_URL}test-profile#3"}}'
    guide = f"<html><div id='root'><script></script><script>{script}</script></div></html>"
    _serve(mocker, {f"{BUILD_GUIDE_BASE_URL}example": guide, f"{PLANNER_API_BASE_URL}test-profile": DOCUMENT})

    planner = load_planner(f"{BUILD_GUIDE_BASE_URL}example")

    assert planner.profile_index == 3
    assert [index for index, _ in planner.visible_profiles] == [1, 2, 3]


def test_guide_without_planner_link_is_reported(mocker) -> None:
    _serve(mocker, {f"{BUILD_GUIDE_BASE_URL}example": "<html><div id='root'><script>none</script></div></html>"})

    with pytest.raises(MaxrollError, match="Couldn't resolve a planner profile"):
        load_planner(f"{BUILD_GUIDE_BASE_URL}example")


def test_game_data_is_overlaid_with_localized_names(mocker) -> None:
    sections = ("affixes", "itemSets", "paragonBoards", "paragonGlyphs", "skills", "uiStrings")
    empty: dict[str, dict[str, str]] = {section: {} for section in sections}
    names = {"items": {"item-1": {"name": "Harlequin Crest"}, "newer": {"name": "Unreleased"}}}
    _serve(
        mocker,
        {
            GAME_DATA_URL: empty | {"items": {"item-1": {"type": "Helm", "magicType": 4}, "unnamed": {"type": "Ring"}}},
            GAME_NAMES_URL: empty | names | {"attributeDescriptions": {"Mixed_Case": "localized"}},
        },
    )

    data = load_game_data()

    assert data["items"] == {
        "item-1": {"type": "Helm", "magicType": 4, "name": "Harlequin Crest"},
        "unnamed": {"type": "Ring"},
    }
    assert data["attributeDescriptions"] == {"mixed_case": "localized"}
