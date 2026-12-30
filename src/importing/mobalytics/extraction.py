import logging
import re
from typing import TYPE_CHECKING

from lxml import etree
from lxml.html import fromstring, tostring
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By

from src.game_data import GameCatalog, ItemType
from src.importing.contracts import ImportSourceError
from src.importing.conversion import as_string_keyed_mapping as _as_mapping
from src.importing.conversion import as_text as _as_text
from src.importing.filters import fix_weapon_type, match_affix_name
from src.importing.web import hover_and_get_tooltip_html
from src.item import Affix, AffixType
from src.perception import clean_str, correct_name

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from lxml.html import HtmlElement
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.type_aliases import JsonValue

LOGGER = logging.getLogger(__name__)
CHARM_ICON_SET_SLUG_REGEX = re.compile(r"/charms/(?P<slug>[^/?#]+?)(?:\.[^/.?#]+)?(?:[?#]|$)")
ITEM_TOOLTIP_CSS = "[data-tippy-root]"
MIN_TYPE_NODE_COUNT = 2
PAGE_DIAGNOSTIC_MARKERS = (
    "__PRELOADED_STATE__",
    "__NEXT_DATA__",
    "self.__next_f",
    "userGeneratedDocumentBySlug",
    "buildVariants",
    "captcha",
    "cloudflare",
    "access denied",
    "forbidden",
    "just a moment",
)


class MobalyticsError(ImportSourceError):
    pass


def _log_mobalytics_page_diagnostics(driver: WebDriver, page: HtmlElement) -> None:
    page_source = str(tostring(page, encoding="unicode"))
    page_source_casefold = page_source.casefold()
    matched_markers = [marker for marker in PAGE_DIAGNOSTIC_MARKERS if marker.casefold() in page_source_casefold]
    LOGGER.debug(
        "Mobalytics page diagnostics: current_url=%r title=%r page_source_length=%s script_count=%s markers=%s",
        driver.current_url,
        driver.title,
        len(page_source),
        len(page.findall(".//script")),
        ", ".join(matched_markers) or "none",
    )


def _extract_mobalytics_season_number(tags: Sequence[Mapping[str, JsonValue]]) -> str:
    for tag in tags:
        if season_match := re.search(r"\bSeason\s+(\d+)\b", _as_text(tag.get("name")), flags=re.IGNORECASE):
            return str(season_match.group(1))
    return ""


def _humanize_mobalytics_slot(slot_type: str) -> str:
    return slot_type.replace("-", " ").capitalize()


def _get_weapon_type_from_slot_tooltip(driver: WebDriver, slot_type: str) -> ItemType | None:
    # Mobalytics hashes class names but derives slot titles from gameSlotSlug.
    slot_title = _humanize_mobalytics_slot(slot_type)
    try:
        trigger = driver.find_element(
            By.XPATH, f"//span[@title='{slot_title}']/ancestor::div[@data-tippy-delegate-id][1]"
        )
    except NoSuchElementException:
        return None
    # Only unique and mythic tooltips reveal the weapon type.
    tooltip_html = hover_and_get_tooltip_html(
        driver=driver, element=trigger, tooltip_css=ITEM_TOOLTIP_CSS, warn_on_timeout=False
    )
    type_nodes = fromstring(tooltip_html or "<div></div>").findall(".//p")
    if len(type_nodes) < MIN_TYPE_NODE_COUNT:
        return None
    type_text = etree.tostring(type_nodes[1], method="text", encoding="unicode")
    return fix_weapon_type(" ".join(type_text.split()))


def _get_legendary_aspect(name: str) -> str:
    if "aspect" not in name.lower():
        return ""
    aspect_name = correct_name(name.lower().replace("aspect", "").strip())
    if aspect_name in GameCatalog().aspect_list:
        return aspect_name
    LOGGER.warning(f"Legendary aspect '{aspect_name}' that is not in our aspect data, unable to add to AspectUpgrades.")
    return ""


def _extract_mobalytics_charm_set_name(item: Mapping[str, JsonValue]) -> str | None:
    icon_url = _as_text(_as_mapping(item.get("gameEntity")).get("iconUrl"))
    match = CHARM_ICON_SET_SLUG_REGEX.search(icon_url)
    if not match:
        return None
    compact_candidate = correct_name(match["slug"]).replace("_", "").replace("-", "")
    return next(
        (
            set_name
            for set_name in GameCatalog().set_list
            if set_name.replace("_", "").replace("-", "") == compact_candidate
        ),
        None,
    )


def _convert_raw_to_affixes(
    raw_stats: Sequence[Mapping[str, JsonValue]],
    import_greater_affixes: bool = False,
    item_type: ItemType | None = None,
    guessed_set_name: str | None = None,
) -> list[Affix]:
    result = []
    for stat in raw_stats:
        text = str(stat["id"]).replace("-", " ")
        stat_clean = clean_str("maximum life" if text.lower() == "max life" else text)
        matched_name = match_affix_name(stat_clean, item_type, guessed_set_name)
        if matched_name is None:
            LOGGER.error(f"Couldn't match {stat=}")
            continue
        affix_obj = Affix(name=matched_name)
        if import_greater_affixes and stat.get("isGreater") is True:
            affix_obj.type = AffixType.greater
        result.append(affix_obj)
    return result
