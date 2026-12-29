import logging
import re
import time
from typing import TYPE_CHECKING

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from src.importing.paragon import class_prefixed_slug
from src.paragon import NODES_LEN, class_slug_from_name, rotation_info_degrees, transform_xy

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.webelement import WebElement

    from src.type_aliases import JsonObject


LOGGER = logging.getLogger(__name__)
PARAGON_NAV_LINK_INDEX = 2


def _parse_board(board_elem: WebElement, class_slug: str) -> JsonObject:
    # The name element starts with the board number, for example "2\nEldritch Bounty \n(Tracker)\nStr 64".
    name_text = board_elem.find_element(By.CLASS_NAME, "paragon__board__name").get_attribute("innerText") or ""
    name = next((line for line in name_text.splitlines() if any(char.isalpha() for char in line)), "")
    glyph_elems = board_elem.find_elements(By.CLASS_NAME, "paragon__board__name__glyph")
    glyph = (glyph_elems[0].get_attribute("innerText") or "").strip(" ()") if glyph_elems else ""
    match = re.search(r"rotate\((-?\d+)deg\)", board_elem.get_attribute("style") or "")
    rotation = int(match[1]) % 360 if match else 0
    nodes = [False] * NODES_LEN
    for tile in board_elem.find_elements(By.CLASS_NAME, "paragon__board__tile"):
        tile_class = tile.get_attribute("class") or ""
        if "active" in tile_class and (position := re.search(r"\br(\d+) c(\d+)\b", tile_class)):
            nodes[transform_xy(x=int(position[2]), y=int(position[1]), rotation_deg=rotation)] = True
    return {
        "Name": class_prefixed_slug(name, class_slug) or "paragon-board",
        "Glyph": class_prefixed_slug(glyph, class_slug),
        "Rotation": rotation_info_degrees(rotation),
        "Nodes": nodes,
    }


def _open_paragon_tab(driver: WebDriver) -> None:
    wait = WebDriverWait(driver, 10)
    nav_links = wait.until(
        lambda d: (
            len(links := d.find_elements(By.CLASS_NAME, "builder__navigation__link")) > PARAGON_NAV_LINK_INDEX and links
        )
    )
    driver.execute_script("arguments[0].click();", nav_links[PARAGON_NAV_LINK_INDEX])
    time.sleep(0.25)
    wait.until(lambda d: d.find_elements(By.CLASS_NAME, "paragon__board"))


def extract_d4builds_paragon_steps(driver: WebDriver, class_name: str) -> list[list[JsonObject]]:
    try:
        if not driver.find_elements(By.CLASS_NAME, "paragon__board"):
            _open_paragon_tab(driver)
        class_slug = class_slug_from_name(class_name)
        return [[_parse_board(board, class_slug) for board in driver.find_elements(By.CLASS_NAME, "paragon__board")]]
    except WebDriverException:
        LOGGER.debug("Could not read the D4Builds paragon boards.", exc_info=True)
        return []
