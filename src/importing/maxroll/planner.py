import json
import logging
import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import lxml.html

from src.importing.contracts import ImportSourceError
from src.importing.web import get_with_retry

if TYPE_CHECKING:
    from src.importing.maxroll.models import GameData, PlannerItem, PlannerProfile
    from src.type_aliases import JsonObject

LOGGER = logging.getLogger(__name__)
BUILD_GUIDE_BASE_URL = "https://maxroll.gg/d4/build-guides/"
PLANNER_BASE_URL = "https://maxroll.gg/d4/planner/"
PLANNER_API_BASE_URL = "https://planners.maxroll.gg/profiles/d4/"
GAME_DATA_URL = "https://assets-ng.maxroll.gg/d4-tools/game/data.min.json?latest"
GAME_NAMES_URL = "https://assets-ng.maxroll.gg/d4-tools/game/data.enus.json?latest"
BUILD_SCRIPT_PREFIX = "window.__remixContext = "
PLANNER_LINK_REGEX = re.compile(r'https://maxroll\.gg/d4/planner/[^"|\\]*')


class MaxrollError(ImportSourceError):
    pass


@dataclass(frozen=True, slots=True)
class PlannerBuild:
    name: str
    class_name: str
    season: str
    profiles: list[PlannerProfile]
    items: dict[str, PlannerItem]
    profile_index: int

    @property
    def visible_profiles(self) -> list[tuple[int, PlannerProfile]]:
        return [(index, profile) for index, profile in enumerate(self.profiles) if profile.get("hidden") is not True]


def load_planner(url: str) -> PlannerBuild:
    planner_url = _planner_link_from_guide(url) if BUILD_GUIDE_BASE_URL in url else url
    planner_id, _, fragment = planner_url.partition(PLANNER_BASE_URL)[2].partition("#")
    document = get_with_retry(url=PLANNER_API_BASE_URL + planner_id).json()
    data = json.loads(document["data"])
    build = PlannerBuild(
        name=document.get("name") or document["class"],
        class_name=document["class"],
        season=str(document.get("season") or ""),
        profiles=data["profiles"],
        items=data["items"],
        profile_index=data["activeProfile"],
    )
    if not fragment.isdecimal():
        return build
    # The fragment counts visible profiles only.
    return replace(build, profile_index=build.visible_profiles[int(fragment) - 1][0])


def _planner_link_from_guide(url: str) -> str:
    page = lxml.html.fromstring(get_with_retry(url=url).text)
    for script in page.findall(".//div[@id='root']/script"):
        text = script.text or ""
        if text.startswith(BUILD_SCRIPT_PREFIX) and (link := PLANNER_LINK_REGEX.search(text)):
            return link.group()
    msg = "Couldn't resolve a planner profile from this Maxroll build guide. Use the planner link directly and please report a bug."
    LOGGER.error(msg)
    raise MaxrollError(msg)


def load_game_data() -> GameData:
    data = cast("dict[str, dict[str, JsonObject]]", get_with_retry(url=GAME_DATA_URL).json())
    names = cast("dict[str, dict[str, JsonObject]]", get_with_retry(url=GAME_NAMES_URL).json())
    for section in ("affixes", "itemSets", "items", "paragonBoards", "paragonGlyphs", "skills", "uiStrings"):
        records = data[section]
        for key, localized in names[section].items():
            # The files update independently, so names can exist before their record.
            if key in records:
                records[key].update(localized)
    descriptions = names["attributeDescriptions"]
    data["attributeDescriptions"] = {key.lower(): description for key, description in descriptions.items()}
    return cast("GameData", data)
