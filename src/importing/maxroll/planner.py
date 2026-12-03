import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import lxml.html

from src.game_data import ItemType
from src.importing.contracts import ImportSourceError
from src.importing.filters import fix_offhand_type, fix_weapon_type, match_to_enum
from src.importing.maxroll.constants import (
    BUILD_GUIDE_BASE_URL,
    BUILD_SCRIPT_PREFIX,
    PLANNER_API_BASE_URL,
    PLANNER_API_REGEX,
    PLANNER_BASE_URL,
    SCRIPT_PATH,
)
from src.importing.web import get_with_retry
from src.perception import correct_name

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)


class MaxrollError(ImportSourceError):
    pass


def find_legendary_aspect(
    mapping_data: Mapping[str, JsonValue], legendary_aspect: JsonObject | list[JsonObject]
) -> str | None:
    if not legendary_aspect:
        return None
    aspect_id = (legendary_aspect[0] if isinstance(legendary_aspect, list) else legendary_aspect).get("nid")
    affixes = cast("dict[str, JsonObject]", mapping_data["affixes"]).values()
    affix = next((affix for affix in affixes if affix.get("id") == aspect_id), {})
    for key in ("prefix", "suffix"):
        if isinstance(name := affix.get(key), str):
            return correct_name(name)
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
    if value not in mapping_data:
        return None
    item_type_str = mapping_data[value]["type"]
    normalized_item_type_str = _normalize_item_type_str_for_import_helpers(item_type_str)
    if (item_type := fix_weapon_type(input_str=normalized_item_type_str)) is not None:
        return item_type
    if (any(substring in normalized_item_type_str for substring in ["focus", "off hand", "shield", "totem"])) and (
        item_type := fix_offhand_type(input_str=normalized_item_type_str, class_str=class_name)
    ) is not None:
        return item_type
    if (res := match_to_enum(enum_class=ItemType, target_string=item_type_str, check_keys=True)) is None:
        LOGGER.error("Couldn't match item type to enum")
    return res


def _normalize_item_type_str_for_import_helpers(item_type_str: str) -> str:
    normalized_item_type = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", item_type_str)
    normalized_item_type = re.sub(r"(?<=[A-Za-z])(?=[12]H\b)", " ", normalized_item_type)
    normalized_item_type = normalized_item_type.replace("-", " ").lower()
    normalized_item_type = " ".join(normalized_item_type.split())
    return re.sub(r"\b([a-z]+)\s+(1h|2h)\b", r"\2 \1", normalized_item_type)


@dataclass(frozen=True, slots=True)
class PlannerBuild:
    all_data: JsonObject
    build_data: JsonObject
    profile_index: int


def load_planner(url: str) -> PlannerBuild:
    planner_url = _planner_link_from_guide(url) if BUILD_GUIDE_BASE_URL in url else url
    planner_id, _, fragment = planner_url.partition(PLANNER_BASE_URL)[2].partition("#")
    all_data = cast("JsonObject", get_with_retry(url=PLANNER_API_BASE_URL + planner_id).json())
    build_data = cast("JsonObject", json.loads(cast("str", all_data["data"])))
    if fragment.isdecimal():
        profiles = cast("list[JsonObject]", build_data["profiles"])
        return PlannerBuild(all_data, build_data, resolve_visible_profile_index(profiles, int(fragment) - 1))
    return PlannerBuild(all_data, build_data, cast("int", build_data["activeProfile"]))


def _planner_link_from_guide(url: str) -> str:
    data = lxml.html.fromstring(get_with_retry(url=url).text, parser=lxml.html.HTMLParser())
    # As of season 13, the link to the planner is stuck in a script so we get it from there
    for script in data.findall(SCRIPT_PATH):
        if (
            script.text
            and script.text.strip().startswith(BUILD_SCRIPT_PREFIX)
            and (planner_match := PLANNER_API_REGEX.search(script.text))
        ):
            return planner_match.group()
    msg = "Couldn't resolve a planner profile from this Maxroll build guide. Use the planner link directly and please report a bug."
    LOGGER.error(msg)
    raise MaxrollError(msg)


def resolve_visible_profile_index(profiles: Sequence[Mapping[str, JsonValue]], visible_profile_index: int) -> int:
    return [index for index, profile in enumerate(profiles) if profile.get("hidden") is not True][visible_profile_index]


__all__ = [name for name in globals() if not name.startswith("__")]
