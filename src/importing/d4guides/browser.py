import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import lxml.html
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait

from src.game_data import GameCatalog, ItemRarity
from src.importing.conversion import as_string_keyed_mapping
from src.importing.web import hover_and_get_tooltip_html

if TYPE_CHECKING:
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.webelement import WebElement

    from src.type_aliases import JsonObject, JsonValue

TALISMAN_TAB_CSS = '[data-tab="talisman"]'
TOOLTIP_CSS = '.item-tooltip[role="tooltip"].item-tooltip--visible'
LOGGER = logging.getLogger(__name__)
PAGE_LOAD_TIMEOUT = 30
SCRIPT_TIMEOUT = 20


@dataclass(frozen=True, slots=True)
class BrowserTalismanItem:
    name: str = ""
    rarity: ItemRarity | None = None
    set_name: str | None = None
    tooltip_lines: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BrowserTalismanSnapshot:
    seals: dict[str, BrowserTalismanItem] = field(default_factory=dict)
    charms: dict[str, BrowserTalismanItem] = field(default_factory=dict)


def variant_url(url: str, slug: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if slug and slug != "default":
        query["v"] = slug
    else:
        query.pop("v", None)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _visible_element(driver: WebDriver, selector: str) -> WebElement | None:
    return next(
        (element for element in driver.find_elements(By.CSS_SELECTOR, selector) if element.is_displayed()), None
    )


def _tooltip_lines(driver: WebDriver, element: WebElement) -> tuple[str, ...]:
    tooltip_html = hover_and_get_tooltip_html(driver=driver, element=element, tooltip_css=TOOLTIP_CSS)
    if not tooltip_html:
        return ()
    tooltip = lxml.html.fromstring(tooltip_html, parser=lxml.html.HTMLParser())
    lines: list[str] = []
    nodes = cast("list[lxml.html.HtmlElement]", tooltip.xpath(".//*[not(*)]"))
    for node in nodes:
        line = " ".join("".join(node.itertext()).split())
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    return tuple(lines)


def _rarity(lines: tuple[str, ...]) -> ItemRarity | None:
    text = " ".join(lines[:5]).casefold()
    for label, rarity in (
        ("mythic unique", ItemRarity.Mythic),
        ("set charm", ItemRarity.Set),
        ("set", ItemRarity.Set),
        ("unique", ItemRarity.Unique),
        ("legendary", ItemRarity.Legendary),
        ("rare", ItemRarity.Rare),
        ("magic", ItemRarity.Magic),
        ("normal", ItemRarity.Common),
    ):
        if label in text:
            return rarity
    return None


def _set_name(lines: tuple[str, ...]) -> str | None:
    normalized_lines = {"_".join(line.casefold().replace("'", "").split()) for line in lines}
    return next((name for name in GameCatalog().set_list if name in normalized_lines), None)


def _item(driver: WebDriver, kind: str, identifier: str) -> BrowserTalismanItem | None:
    element = _visible_element(driver, f'#talisman-container [data-{kind}-id="{identifier}"]')
    if element is None:
        return None
    lines = _tooltip_lines(driver, element)
    if not lines:
        return None
    return BrowserTalismanItem(name=lines[0], rarity=_rarity(lines), set_name=_set_name(lines), tooltip_lines=lines)


def _catalog_entries(value: JsonValue, kind: str) -> dict[str, JsonObject]:
    if not isinstance(value, Sequence) or isinstance(value, str):
        return {}
    result = {}
    for raw in value:
        if not isinstance(raw, Mapping):
            continue
        entry = as_string_keyed_mapping(raw)
        identifier = entry.get("id") or entry.get(f"{kind}_id")
        if identifier is not None:
            result[str(identifier)] = entry
    return result


def _entry_lines(entry: JsonObject) -> tuple[str, ...]:
    lines = [str(entry[key]) for key in ("name", "rarity", "effect_text") if bool(entry.get(key))]
    for key in ("affixes", "stats"):
        values = entry.get(key)
        if not isinstance(values, Sequence) or isinstance(values, str):
            continue
        for value in values:
            item = as_string_keyed_mapping(value) if isinstance(value, Mapping) else {}
            lines.append(str(item.get("text") or item.get("name") or value))
    return tuple(lines)


def _catalog_snapshot(driver: WebDriver, seal_id: str | None, charm_ids: list[str]) -> BrowserTalismanSnapshot | None:
    driver.set_script_timeout(SCRIPT_TIMEOUT)
    data = driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        const version = document.querySelector('meta[name="game-version"]')?.content || '';
        const headers = version ? {'X-Game-Version': version} : {};
        fetch('/api/v1/talisman.php?resource=all&lang=en', {headers})
            .then(response => response.json())
            .then(payload => done(payload?.success ? payload.data : null))
            .catch(() => done(null));
        """
    )
    if not isinstance(data, Mapping):
        return None
    envelope = {str(key): value for key, value in data.items()}
    seals = _catalog_entries(envelope.get("seals"), "seal")
    charms = _catalog_entries(envelope.get("charms"), "charm")
    sets = _catalog_entries(envelope.get("sets"), "set")

    seal_items = {}
    if seal_id is not None and (seal := seals.get(seal_id)) is not None:
        lines = _entry_lines(seal)
        seal_items[seal_id] = BrowserTalismanItem(
            name=str(seal.get("name") or ""), rarity=_rarity(lines), tooltip_lines=lines
        )
    charm_items = {}
    for identifier in dict.fromkeys(charm_ids):
        charm = charms.get(identifier)
        if charm is None:
            continue
        lines = _entry_lines(charm)
        set_entry = sets.get(str(charm.get("set_id")), {})
        set_name = _set_name((str(set_entry.get("name") or ""),))
        charm_items[identifier] = BrowserTalismanItem(
            name=str(charm.get("name") or ""), rarity=_rarity(lines), set_name=set_name, tooltip_lines=lines
        )
    return BrowserTalismanSnapshot(seals=seal_items, charms=charm_items)


def _load_page(driver: WebDriver, url: str) -> None:
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    try:
        driver.get(url)
    except TimeoutException:
        LOGGER.warning("D4Guides page load exceeded %s seconds; continuing with the rendered DOM.", PAGE_LOAD_TIMEOUT)
        driver.execute_script("window.stop();")


def extract_talisman_snapshot(
    driver: WebDriver, url: str, seal_id: str | None, charm_ids: list[str]
) -> BrowserTalismanSnapshot:
    _load_page(driver, url)
    tab = cast(
        "WebElement", WebDriverWait(driver, 20).until(lambda current: _visible_element(current, TALISMAN_TAB_CSS))
    )
    if (snapshot := _catalog_snapshot(driver, seal_id, charm_ids)) is not None:
        return snapshot
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});arguments[0].click();", tab)
    try:
        WebDriverWait(driver, 20).until(
            lambda current: (
                (seal_id is None or _visible_element(current, f'[data-seal-id="{seal_id}"]') is not None)
                and all(
                    _visible_element(current, f'[data-charm-id="{identifier}"]') is not None for identifier in charm_ids
                )
            )
        )
    except TimeoutException as error:
        seal_count = len(driver.find_elements(By.CSS_SELECTOR, "#talisman-container [data-seal-id]"))
        charm_count = len(driver.find_elements(By.CSS_SELECTOR, "#talisman-container [data-charm-id]"))
        msg = (
            "D4Guides did not render the selected Talisman items: "
            f"requested seal={seal_id!r}, charms={charm_ids!r}; rendered seals={seal_count}, charms={charm_count}"
        )
        raise TimeoutException(msg) from error
    seals = {}
    if seal_id is not None and (seal := _item(driver, "seal", seal_id)) is not None:
        seals[seal_id] = seal
    charms = {
        identifier: charm
        for identifier in dict.fromkeys(charm_ids)
        if (charm := _item(driver, "charm", identifier)) is not None
    }
    return BrowserTalismanSnapshot(seals=seals, charms=charms)
