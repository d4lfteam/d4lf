from dataclasses import dataclass
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

from selenium.webdriver.common.options import PageLoadStrategy
from selenium.webdriver.remote.webdriver import WebDriver

from src.game_data import GameCatalog, ItemRarity
from src.importing.d4guides.affixes import to_affix
from src.importing.filters import create_charm_filter, create_seal_filter, is_unique_like_rarity, match_to_enum
from src.importing.web import get_json_in_browser, setup_undetected_webdriver
from src.perception import correct_name

if TYPE_CHECKING:
    from src.importing.contracts import ImportOptions
    from src.importing.pipeline import Variant

CATALOG_URL = "https://d4guides.gg/api/v1/talisman.php?resource=all"


class CharmAffix(TypedDict):
    name: str


class TalismanSetup(TypedDict):
    seal_id: int | None
    charms: list[int | None]
    # D4Guides sends a sparse charm slot list as an object keyed by slot index.
    charm_affixes: list[list[CharmAffix]] | dict[str, list[CharmAffix]]


class _Entry(TypedDict):
    id: int
    name: str
    rarity: str
    set_id: NotRequired[int | None]


class _Set(TypedDict):
    id: int
    name: str


class _CatalogData(TypedDict):
    seals: list[_Entry]
    charms: list[_Entry]
    sets: list[_Set]


class _CatalogResponse(TypedDict):
    data: _CatalogData


@dataclass(frozen=True, slots=True)
class TalismanCatalog:
    seals: dict[int | None, _Entry]
    charms: dict[int | None, _Entry]
    sets: dict[int | None, str]


def load_talisman_catalog(url: str) -> TalismanCatalog:
    driver = setup_undetected_webdriver(page_load_strategy=PageLoadStrategy.eager)
    try:
        # SeleniumBase overrides get() and can lose ChromeDriver while switching tabs. Keep the catalog fetch in this tab.
        WebDriver.get(driver, url)
        data = cast("_CatalogResponse", get_json_in_browser(driver, CATALOG_URL))["data"]
    finally:
        driver.quit()
    return TalismanCatalog(
        seals={entry["id"]: entry for entry in data["seals"]},
        charms={entry["id"]: entry for entry in data["charms"]},
        sets={
            entry["id"]: name
            for entry in data["sets"]
            if (name := correct_name(entry["name"])) in GameCatalog().set_list
        },
    )


def _rarity_and_unique(entry: _Entry) -> tuple[ItemRarity, str | None] | None:
    rarity = match_to_enum(ItemRarity, entry["rarity"].removesuffix("_unique"))
    if rarity is None:
        return None
    if not is_unique_like_rarity(rarity):
        return rarity, None
    unique_name = correct_name(entry["name"])
    return (rarity, unique_name) if unique_name in GameCatalog().aspect_unique_dict else None


def add_talismans(result: Variant, setup: TalismanSetup, catalog: TalismanCatalog, options: ImportOptions) -> None:
    seal = catalog.seals.get(setup["seal_id"])
    if options.import_seals and seal is not None and (parsed := _rarity_and_unique(seal)) is not None:
        seal_filter = create_seal_filter([], options.require_greater_affixes, parsed[1])
        seal_filter.rarities = [parsed[0]]
        result.seal_filters.append(seal_filter)
    if not options.import_charms:
        return
    raw_affixes = setup["charm_affixes"]
    slot_affixes = (
        raw_affixes if isinstance(raw_affixes, dict) else {str(i): affixes for i, affixes in enumerate(raw_affixes)}
    )
    for index, charm_id in enumerate(setup["charms"]):
        charm = catalog.charms.get(charm_id)
        if charm is None or (parsed := _rarity_and_unique(charm)) is None:
            continue
        set_id = charm.get("set_id")
        if set_id is not None and set_id not in catalog.sets:
            continue
        affixes = [
            affix
            for raw in slot_affixes.get(str(index), [])
            if (affix := to_affix(raw["name"], GameCatalog().charm_affix_dict)) is not None
        ]
        charm_filter = create_charm_filter(
            affixes, options.require_greater_affixes, parsed[1], catalog.sets.get(set_id)
        )
        charm_filter.rarities = [parsed[0]]
        result.charm_filters.append(charm_filter)
