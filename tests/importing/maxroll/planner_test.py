import json

import pytest

from src.game_data import ItemType
from src.importing import ImportSourceError
from src.importing.maxroll.constants import (
    BUILD_GUIDE_BASE_URL,
    BUILD_SCRIPT_PREFIX,
    PLANNER_API_BASE_URL,
    PLANNER_BASE_URL,
)
from src.importing.maxroll.planner import (
    MaxrollError,
    _normalize_item_type_str_for_import_helpers,
    find_item_type,
    load_planner,
    resolve_visible_profile_index,
)


def test_maxroll_errors_are_import_source_errors() -> None:
    assert issubclass(MaxrollError, ImportSourceError)


def test_maxroll_planner_normalizes_weapon_hands() -> None:
    assert _normalize_item_type_str_for_import_helpers("TwoHandedSword") == "two handed sword"


def test_load_planner_nonnumeric_fragment_uses_active_profile(mocker) -> None:
    response = mocker.Mock()
    response.json.return_value = {"data": json.dumps({"activeProfile": 2})}
    get = mocker.patch("src.importing.maxroll.planner.get_with_retry", return_value=response)

    planner = load_planner(f"{PLANNER_BASE_URL}test-profile#paperdoll=3,2,1")

    assert (planner.profile_index, planner.profile_index_is_visible_position) == (2, False)
    get.assert_called_once_with(url=f"{PLANNER_API_BASE_URL}test-profile")


def test_load_planner_resolves_guide_once_and_uses_numeric_fragment_as_visible_position(mocker) -> None:
    guide = mocker.Mock(
        text=f"<html><div id='root'><script>{BUILD_SCRIPT_PREFIX} \"{PLANNER_BASE_URL}test-profile#3\"</script></div></html>"
    )
    planner = mocker.Mock()
    planner.json.return_value = {"data": json.dumps({"profiles": []})}
    get = mocker.patch("src.importing.maxroll.planner.get_with_retry", side_effect=[guide, planner])

    result = load_planner(f"{BUILD_GUIDE_BASE_URL}example")

    assert (result.build_data, result.profile_index, result.profile_index_is_visible_position) == (
        {"profiles": []},
        2,
        True,
    )
    assert [call.kwargs["url"] for call in get.call_args_list] == [
        f"{BUILD_GUIDE_BASE_URL}example",
        f"{PLANNER_API_BASE_URL}test-profile",
    ]


@pytest.mark.parametrize(
    ("type_name", "class_name", "expected"),
    [
        pytest.param("2H Sword", "Barbarian", ItemType.Sword2H, id="weapon-type-with-slot-context"),
        pytest.param("FocusBookOffHand", "Sorcerer", ItemType.Focus, id="offhand-type-with-slot-and-class-context"),
        pytest.param("1HFocus", "Sorcerer", ItemType.Focus, id="offhand-type-implied-by-item-type"),
    ],
)
def test_find_item_type_applies_maxroll_type_fixes(type_name: str, class_name: str, expected: ItemType) -> None:
    mapping_data = {"item-1": {"type": type_name}}
    assert find_item_type(mapping_data=mapping_data, value="item-1", class_name=class_name) == expected


def test_resolve_visible_profile_index_skips_hidden_profiles() -> None:
    profiles = [
        {"name": "Any hidden variant name", "hidden": True},
        {"name": "Visible variant A"},
        {"name": "Visible variant B"},
        {"name": "Visible variant C"},
    ]

    assert resolve_visible_profile_index(profiles=profiles, visible_profile_index=2) == 3
