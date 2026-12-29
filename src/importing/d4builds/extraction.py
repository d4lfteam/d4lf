import logging
import re
from typing import TYPE_CHECKING

from lxml.html import HtmlElement, fromstring
from selenium.webdriver.common.by import By

from src.game_data import ItemType
from src.importing.d4builds.constants import (
    ACTIVE_CHARM_CSS,
    ACTIVE_SEAL_CSS,
    CHARM_TOOLTIP_CSS,
    CHARM_TOOLTIP_SET_NAME_XPATH,
    CHARM_TOOLTIP_UNIQUE_XPATH,
    CHARM_TOOLTIP_VALUE_XPATH,
    PAPERDOLL_GEAR_ICON_CSS,
    PAPERDOLL_ITEM_SLOT_CSS,
    PAPERDOLL_WEAPON_ITEM_CSS,
    SEAL_TOOLTIP_CSS,
    SEAL_TOOLTIP_VALUE_XPATH,
    UNIQUE_TOOLTIP_CSS,
    UNIQUE_TOOLTIP_SLOT_XPATH,
)
from src.importing.d4builds.metadata import first_text, texts
from src.importing.filters import create_charm_filter, create_seal_filter, fix_weapon_type, match_affix_name
from src.importing.web import hover_and_get_tooltip_html
from src.item import Affix
from src.perception import clean_str, correct_name

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.webelement import WebElement

    from src.profiles import CharmFilterModel, SealFilterModel

LOGGER = logging.getLogger(__name__)


def _corrections(input_str: str) -> str:
    input_str = input_str.lower()
    if input_str == "max life":
        return "maximum life"
    if input_str == "total armor":
        return "armor"
    if "charm slot" in input_str:
        return "charm slot"
    return re.sub("ranks(?: to| of)?", "to", input_str)


def _parse_tooltip(tooltip_html: str) -> HtmlElement:
    # The HTML is empty when the tooltip never appeared.
    return fromstring(tooltip_html or "<div></div>")


def _get_weapon_paperdoll_icons(driver: WebDriver) -> dict[str, WebElement]:
    # Hovering is slow, so only hover slots whose item_type the affix bullets couldn't resolve.
    result = {}
    for item in driver.find_elements(By.CSS_SELECTOR, PAPERDOLL_WEAPON_ITEM_CSS):
        slot_elements = item.find_elements(By.CSS_SELECTOR, PAPERDOLL_ITEM_SLOT_CSS)
        icon_elements = item.find_elements(By.CSS_SELECTOR, PAPERDOLL_GEAR_ICON_CSS)
        if not slot_elements or not icon_elements:
            continue
        slot = slot_elements[0].text
        if slot == "2H Weapon":  # This happens when a build has a weapon and no offhand
            slot = "Weapon"
        result[slot] = icon_elements[0]
    return result


def _get_weapon_type_from_paperdoll_tooltip(driver: WebDriver, icon: WebElement) -> ItemType | None:
    # Only unique and mythic tooltips reveal the weapon type.
    tooltip_html = hover_and_get_tooltip_html(
        driver=driver, element=icon, tooltip_css=UNIQUE_TOOLTIP_CSS, warn_on_timeout=False
    )
    return fix_weapon_type(first_text(_parse_tooltip(tooltip_html), UNIQUE_TOOLTIP_SLOT_XPATH))


def _affixes_from_tooltip_values(
    values: list[str], item_type: ItemType, guessed_set_name: str | None = None
) -> list[Affix]:
    affixes = []
    for text in values:
        affix_name = match_affix_name(clean_str(_corrections(text)), item_type, guessed_set_name)
        if affix_name is None:
            LOGGER.error(f"Couldn't match D4Builds seal/charm tooltip affix {text=}")
            continue
        affixes.append(Affix(name=affix_name))
    return affixes


def _extract_seal_charm_filters(
    driver: WebDriver, require_gas: bool
) -> tuple[list[CharmFilterModel], list[SealFilterModel]]:
    charm_filters = []
    for charm_element in driver.find_elements(By.CSS_SELECTOR, ACTIVE_CHARM_CSS):
        tooltip_html = hover_and_get_tooltip_html(driver=driver, element=charm_element, tooltip_css=CHARM_TOOLTIP_CSS)
        if (charm_filter := _create_charm_filter_from_tooltip_html(tooltip_html, require_gas)) is not None:
            charm_filters.append(charm_filter)

    set_names = list(dict.fromkeys(name for charm_filter in charm_filters for name in charm_filter.set))
    if len(set_names) > 1:
        LOGGER.warning(
            "Found multiple charm sets in D4Builds build (%s); using %s for set-specific seal affixes.",
            ", ".join(set_names),
            set_names[0],
        )
    guessed_set_name = set_names[0] if set_names else None

    seal_filters = []
    for seal_element in driver.find_elements(By.CSS_SELECTOR, ACTIVE_SEAL_CSS):
        tooltip_html = hover_and_get_tooltip_html(driver=driver, element=seal_element, tooltip_css=SEAL_TOOLTIP_CSS)
        seal_filter = _create_seal_filter_from_tooltip_html(tooltip_html, require_gas, guessed_set_name)
        if seal_filter is not None:
            seal_filters.append(seal_filter)
    return charm_filters, seal_filters


def _create_seal_filter_from_tooltip_html(
    tooltip_html: str, require_gas: bool, guessed_set_name: str | None = None
) -> SealFilterModel | None:
    values = texts(_parse_tooltip(tooltip_html), SEAL_TOOLTIP_VALUE_XPATH)
    affixes = _affixes_from_tooltip_values(values, ItemType.HoradricSeal, guessed_set_name)
    return create_seal_filter(affixes, require_gas) if affixes else None


def _create_charm_filter_from_tooltip_html(tooltip_html: str, require_gas: bool) -> CharmFilterModel | None:
    tooltip = _parse_tooltip(tooltip_html)
    set_name = correct_name(first_text(tooltip, CHARM_TOOLTIP_SET_NAME_XPATH)) or None
    unique_name = correct_name(first_text(tooltip, CHARM_TOOLTIP_UNIQUE_XPATH)) or None
    affixes = _affixes_from_tooltip_values(texts(tooltip, CHARM_TOOLTIP_VALUE_XPATH), ItemType.Charm)
    if not affixes and unique_name is None and set_name is None:
        return None
    return create_charm_filter(affixes, require_gas, unique_name, set_name)
