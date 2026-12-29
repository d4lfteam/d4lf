import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lxml import etree

from src.game_data import GameCatalog
from src.importing.contracts import ImportSourceError
from src.importing.d4builds.constants import (
    BUILD_DESCRIPTION_XPATH,
    BUILD_HEADER_INPUT_XPATH,
    CLASS_XPATH,
    PAPERDOLL_ITEM_SLOT_XPATH,
    PAPERDOLL_ITEM_UNIQUE_NAME_XPATH,
    PAPERDOLL_ITEM_XPATH,
    PAPERDOLL_LEGENDARY_ASPECT_XPATH,
    SEASON_DROPDOWN_XPATH,
    VARIANT_INPUT_XPATH,
)
from src.importing.filters import get_class_name
from src.perception import correct_name

if TYPE_CHECKING:
    from lxml.html import HtmlElement

LOGGER = logging.getLogger(__name__)


class D4BuildsError(ImportSourceError):
    pass


@dataclass(frozen=True, slots=True)
class BuildPage:
    data: HtmlElement
    class_name: str
    build_header: str
    season_number: str
    variant_name: str


def read_build_page(data: HtmlElement) -> BuildPage:
    season = re.search(r"\bSeason\s+(\d+)\b", first_text(data, SEASON_DROPDOWN_XPATH), flags=re.IGNORECASE)
    return BuildPage(
        data=data,
        class_name=get_class_name(first_text(data, CLASS_XPATH)),
        build_header=first_text(data, BUILD_DESCRIPTION_XPATH) or _first_input_value(data, BUILD_HEADER_INPUT_XPATH),
        season_number=season[1] if season else "",
        variant_name=_first_input_value(data, VARIANT_INPUT_XPATH) or first_text(data, VARIANT_INPUT_XPATH),
    )


def unique_names_by_slot(data: HtmlElement) -> dict[str, str | None]:
    if not (items := data.xpath(PAPERDOLL_ITEM_XPATH)):
        LOGGER.error(msg := "No items found")
        raise D4BuildsError(msg)
    result: dict[str, str | None] = {}
    for item in items:
        if slot_nodes := item.xpath(PAPERDOLL_ITEM_SLOT_XPATH):
            slot = slot_nodes[0].text or ""
            unique_names = item.xpath(PAPERDOLL_ITEM_UNIQUE_NAME_XPATH)
            result["Weapon" if slot == "2H Weapon" else slot] = (unique_names[0].text or "") if unique_names else None
    return result


def legendary_aspects(data: HtmlElement) -> list[str]:
    result = []
    for aspect in data.xpath(PAPERDOLL_LEGENDARY_ASPECT_XPATH):
        if not aspect.text:
            continue
        aspect_name = correct_name(aspect.text.lower().replace("aspect", "").strip())
        if aspect_name in GameCatalog().aspect_list:
            result.append(aspect_name)
        else:
            LOGGER.warning(
                f"Legendary aspect '{aspect_name}' that is not in our aspect data, unable to add to AspectUpgrades."
            )
    return result


def texts(data: HtmlElement, xpath: str) -> list[str]:
    return [
        text
        for node in data.xpath(xpath)
        if (text := " ".join(etree.tostring(node, method="text", encoding="unicode").split()))
    ]


def first_text(data: HtmlElement, xpath: str) -> str:
    return next(iter(texts(data, xpath)), "")


def _first_input_value(data: HtmlElement, xpath: str) -> str:
    return next((node.get("value", "").strip() for node in data.xpath(xpath)), "")
