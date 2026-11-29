import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import lxml.html

from src.game_data import ItemType
from src.importing.contracts import ImportSourceError
from src.importing.conversion import as_string_keyed_mapping as _as_mapping
from src.importing.filters import fix_offhand_type, fix_weapon_type, match_to_enum
from src.importing.maxroll.constants import (
    BUILD_GUIDE_BASE_URL,
    BUILD_SCRIPT_PREFIX,
    PLANNER_API_BASE_URL,
    PLANNER_API_REGEX,
    PLANNER_BASE_URL,
)
from src.importing.web import get_with_retry
from src.perception import correct_name

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
PLANNER_URL_SPLIT_PART_COUNT = 2


class MaxrollError(ImportSourceError):
    pass


def find_legendary_aspect(
    mapping_data: Mapping[str, JsonValue], legendary_aspect: Mapping[str, JsonValue] | list[JsonValue]
) -> str | None:
    if not legendary_aspect:
        return None

    if isinstance(legendary_aspect, list):
        if not legendary_aspect:
            return None
        first_aspect = legendary_aspect[0]
        if not isinstance(first_aspect, dict):
            return None
        aspect_data = _as_mapping(first_aspect)
    else:
        aspect_data = _as_mapping(legendary_aspect)

    aspect_id = aspect_data.get("nid")
    for raw_affix in _as_mapping(mapping_data.get("affixes")).values():
        affix = _as_mapping(raw_affix)
        if affix.get("id") != aspect_id:
            continue

        prefix = affix.get("prefix")
        if isinstance(prefix, str):
            return correct_name(prefix) or None
        suffix = affix.get("suffix")
        if isinstance(suffix, str):
            return correct_name(suffix) or None
        return None

    return None


def unique_name_special_handling(unique_name: str) -> str:
    match unique_name:
        case "[PH] Season 7 Necro Pants":
            return "kessimes_legacy"
        case "[PH] Season 7 Barb Chest":
            return "mantle_of_mountains_fury"
        case _:
            return unique_name.replace("\xa0", " ")


def find_item_type(mapping_data: Mapping[str, Mapping[str, str]], value: str, class_name: str = "") -> ItemType | None:
    for d_key, d_value in mapping_data.items():
        if d_key == value:
            item_type_str = d_value["type"]
            normalized_item_type_str = _normalize_item_type_str_for_import_helpers(item_type_str)
            if (item_type := fix_weapon_type(input_str=normalized_item_type_str)) is not None:
                return item_type
            if (
                any(substring in normalized_item_type_str for substring in ["focus", "off hand", "shield", "totem"])
            ) and (item_type := fix_offhand_type(input_str=normalized_item_type_str, class_str=class_name)) is not None:
                return item_type
            if (res := match_to_enum(enum_class=ItemType, target_string=item_type_str, check_keys=True)) is None:
                LOGGER.error("Couldn't match item type to enum")
                return None
            return res
    return None


def _normalize_item_type_str_for_import_helpers(item_type_str: str) -> str:
    normalized_item_type = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", item_type_str)
    normalized_item_type = re.sub(r"(?<=[A-Za-z])(?=[12]H\b)", " ", normalized_item_type)
    normalized_item_type = normalized_item_type.replace("-", " ").lower()
    normalized_item_type = " ".join(normalized_item_type.split())
    return re.sub(r"\b([a-z]+)\s+(1h|2h)\b", r"\2 \1", normalized_item_type)


@dataclass(frozen=True, slots=True)
class PlannerBuild:
    """Planner API payload plus the profile selected by the imported URL."""

    all_data: JsonObject
    build_data: JsonObject
    profile_index: int
    profile_index_is_visible_position: bool


def load_planner(url: str) -> PlannerBuild:
    """Resolve a build guide or planner URL and fetch its planner API payload once."""
    planner_suffix = (_planner_link_from_guide(url) if BUILD_GUIDE_BASE_URL in url else url).split(PLANNER_BASE_URL)
    if len(planner_suffix) != PLANNER_URL_SPLIT_PART_COUNT:
        LOGGER.error(msg := "Invalid planner url")
        raise MaxrollError(msg)
    planner_id, fragment_separator, fragment = planner_suffix[1].partition("#")
    visible_position = bool(fragment_separator) and fragment.isdecimal()
    try:
        all_data = cast("JsonObject", get_with_retry(url=PLANNER_API_BASE_URL + planner_id).json())
    except ConnectionError as exc:
        if visible_position:
            raise
        LOGGER.exception(msg := "Couldn't get planner")
        raise MaxrollError(msg) from exc
    if visible_position:
        build_data = cast("JsonObject", json.loads(str(all_data["data"])))
        return PlannerBuild(all_data, build_data, int(fragment) - 1, profile_index_is_visible_position=True)
    raw_data = _as_mapping(all_data).get("data")
    if not isinstance(raw_data, str):
        message = "Planner API response did not contain encoded data"
        raise MaxrollError(message)
    build_data = cast("JsonObject", json.loads(raw_data))
    active_profile = _as_mapping(build_data).get("activeProfile")
    if not isinstance(active_profile, int) or isinstance(active_profile, bool):
        message = "Planner API response did not contain an integer active profile"
        raise MaxrollError(message)
    return PlannerBuild(all_data, build_data, active_profile, profile_index_is_visible_position=False)


def _planner_link_from_guide(url: str) -> str:
    """Find the planner link embedded in a build guide."""
    try:
        r = get_with_retry(url=url)
    except ConnectionError as exc:
        LOGGER.exception(msg := "Couldn't get build guide")
        raise MaxrollError(msg) from exc
    data = lxml.html.fromstring(r.text, parser=lxml.html.HTMLParser())
    # As of season 13, the link to the planner is stuck in a script so we get it from there
    root = data.find(".//div[@id='root']")
    script_elements = root.findall("script") if root is not None else []
    for script_element in script_elements:
        if script_element.text and script_element.text.strip().startswith(BUILD_SCRIPT_PREFIX):
            planner_match = PLANNER_API_REGEX.search(script_element.text)
            if planner_match is not None and planner_match.group():
                return planner_match.group()

    msg = "Couldn't resolve a planner profile from this Maxroll build guide. Use the planner link directly and please report a bug."
    LOGGER.error(msg)
    raise MaxrollError(msg)


def resolve_visible_profile_index(profiles: Sequence[Mapping[str, JsonValue]], visible_profile_index: int) -> int:
    visible_index = 0
    for profile_index, profile in enumerate(profiles):
        if bool(profile.get("hidden")):
            continue
        if visible_index == visible_profile_index:
            return profile_index
        visible_index += 1
    return visible_profile_index


__all__ = [name for name in globals() if not name.startswith("__")]
