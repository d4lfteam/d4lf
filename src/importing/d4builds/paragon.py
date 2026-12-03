import logging
import re
import time
from typing import TYPE_CHECKING

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from src.importing.paragon import class_prefixed_slug
from src.paragon import NODES_LEN
from src.paragon import class_slug_from_name as _class_slug_from_name
from src.paragon import rotation_info_degrees as _rotation_info_degrees
from src.paragon import transform_xy as _transform_xy

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.webelement import WebElement

    from src.type_aliases import JsonObject


LOGGER = logging.getLogger(__name__)
PARAGON_NAV_LINK_MIN_COUNT = 3
BOARD_ID_ATTRIBUTES = ("data-board", "data-board-id", "data-id", "data-name", "data-board-name", "data-boardname")
ATTRIBUTES_SCRIPT = (
    "var a=arguments[0].attributes; var o={}; for (var i=0;i<a.length;i++){o[a[i].name]=a[i].value}; return o;"
)


def _board_id(attrs: dict[str, str]) -> str:
    for key in BOARD_ID_ATTRIBUTES:
        if value := attrs.get(key, "").strip():
            return value
    return next(
        (
            value.strip()
            for value in attrs.values()
            if re.fullmatch(r"[A-Za-z0-9_-]{3,64}", value.strip()) and "-" in value
        ),
        "",
    )


def _parse_board(driver: WebDriver, board_elem: WebElement, class_slug: str) -> JsonObject:
    name_raw = board_elem.find_element(By.CLASS_NAME, "paragon__board__name").get_attribute("innerText") or ""
    lines = [line.strip() for line in name_raw.splitlines() if line.strip()]
    name_display = next((line for line in lines if any(ch.isalpha() for ch in line)), lines[0] if lines else "")
    board_id = _board_id(driver.execute_script(ATTRIBUTES_SCRIPT, board_elem))
    name_slug = class_prefixed_slug(board_id or name_display, class_slug)
    if not name_slug and lines and lines[0].isdigit():
        name_slug = f"board-{lines[0]}"
    glyph_elems = board_elem.find_elements(By.CLASS_NAME, "paragon__board__name__glyph")
    glyph_raw = (glyph_elems[0].get_attribute("innerText") or "") if glyph_elems else ""
    glyph_slug = class_prefixed_slug(glyph_raw.replace("(", "").replace(")", "").strip(), class_slug)
    match = re.search(r"rotate\((-?\d+)deg\)", board_elem.get_attribute("style") or "")
    rotate_int = int(match.group(1)) % 360 if match else 0
    nodes = [False] * NODES_LEN
    for tile in board_elem.find_elements(By.CLASS_NAME, "paragon__board__tile"):
        classes = tile.get_attribute("class") or ""
        if "active" not in classes:
            continue
        parts = classes.split()
        row = next((part for part in parts if part.startswith("r")), "r0")
        column = next((part for part in parts if part.startswith("c")), "c0")
        r = int("".join(ch for ch in row if ch.isdigit()) or "0")
        c = int("".join(ch for ch in column if ch.isdigit()) or "0")
        idx = _transform_xy(x=c, y=r, rotation_deg=rotate_int)
        if 0 <= idx < NODES_LEN:
            nodes[idx] = True
    return {
        "Name": name_slug or "paragon-board",
        "Glyph": glyph_slug,
        "Rotation": _rotation_info_degrees(rotate_int),
        "Nodes": nodes,
    }


def _parse_d4builds_paragon_boards(driver: WebDriver, class_slug: str) -> list[list[JsonObject]]:
    boards = [
        _parse_board(driver, board_elem, class_slug)
        for board_elem in driver.find_elements(By.CLASS_NAME, "paragon__board")
    ]
    return [boards] if boards else []


def _open_paragon_tab(driver: WebDriver, wait: WebDriverWait[WebDriver]) -> None:
    try:
        wait.until(lambda d: len(d.find_elements(By.CLASS_NAME, "builder__navigation__link")) > 0)
    except TimeoutException:
        LOGGER.debug("Timed out waiting for D4Builds navigation links (continuing).")
    nav_links = driver.find_elements(By.CLASS_NAME, "builder__navigation__link")
    if len(nav_links) >= PARAGON_NAV_LINK_MIN_COUNT:
        element = nav_links[2]
    else:
        element = driver.find_element(By.XPATH, "//*[contains(normalize-space(.), 'Paragon')]")
    driver.execute_script("arguments[0].click();", element)
    time.sleep(0.25)
    wait.until(lambda d: len(d.find_elements(By.CLASS_NAME, "paragon__board")) > 0)


def extract_d4builds_paragon_steps(
    driver: WebDriver, class_name: str = "", *, wait: WebDriverWait[WebDriver] | None = None
) -> list[list[JsonObject]]:
    try:
        if not driver.find_elements(By.CLASS_NAME, "paragon__board"):
            _open_paragon_tab(driver, wait or WebDriverWait(driver, 10))
        return _parse_d4builds_paragon_boards(driver, _class_slug_from_name(class_name))
    except WebDriverException:
        LOGGER.debug("Could not read the D4Builds paragon boards.", exc_info=True)
        return []
