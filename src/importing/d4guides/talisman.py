import logging
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, cast

from src.game_data import GameCatalog, ItemRarity
from src.importing.conversion import as_string_keyed_mapping
from src.importing.filters import create_charm_filter, create_seal_filter, match_to_enum
from src.item import Affix, AffixType

if TYPE_CHECKING:
    from src.importing.contracts import ImportRequest
    from src.importing.d4guides.browser import BrowserTalismanSnapshot
    from src.importing.d4guides.catalog import D4GuidesCatalogs
    from src.importing.pipeline import Variant
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)


def _normalized(value: str) -> str:
    value = value.casefold().replace("\u2019", "").replace("'", "")
    value = re.sub(r"^[+\-\d.,\[\]\s%x\u00d7]+", "", value)
    value = re.sub(r"^(?:skill\s+)?ranks?\s+to\s+", "to ", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _known_name(value: str, names: Mapping[str, str]) -> str | None:
    target = _normalized(value)
    return next((key for key, label in names.items() if target in {_normalized(key), _normalized(label)}), None)


def _known_unique(value: str) -> str | None:
    normalized = value.casefold().replace("'", "").replace(",", "").replace(" ", "_")
    return normalized if normalized in GameCatalog().aspect_unique_dict else None


def _rarity(value: str) -> ItemRarity | None:
    return match_to_enum(ItemRarity, value.replace("_unique", ""), check_keys=True)


def _entry_name(entry: JsonObject) -> str:
    return str(entry.get("name") or entry.get("name_en") or entry.get("label") or "")


def _affixes(
    value: JsonValue, names: Mapping[str, str], request: ImportRequest, *, log_unsupported: bool = True
) -> list[Affix]:
    if not isinstance(value, Sequence) or isinstance(value, str):
        return []
    result: list[Affix] = []
    for raw_affix in value:
        affix = as_string_keyed_mapping(raw_affix) if isinstance(raw_affix, Mapping) else {}
        text = str(affix.get("text") or affix.get("name") or raw_affix or "")
        name = _known_name(text, names)
        if name is None:
            if log_unsupported:
                LOGGER.info("Skipping unsupported D4Guides talisman affix: %s", text)
            continue
        greater = bool(affix.get("ga")) and request.options.import_greater_affixes
        result.append(Affix(name=name, text=text, type=AffixType.greater if greater else AffixType.normal))
    return result


def _charm_affixes(value: JsonValue, index: int) -> JsonValue:
    if isinstance(value, Sequence) and not isinstance(value, str):
        return cast("JsonValue", value[index]) if index < len(value) else None
    if isinstance(value, Mapping):
        return cast("JsonValue", value.get(str(index)))
    return None


def _has_affixes(value: JsonValue) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, str) and bool(value)


def _known_set(entry: JsonObject, sets: Mapping[str, JsonObject]) -> str | None:
    set_entry = sets.get(str(entry.get("set_id")), {})
    set_name = _entry_name(set_entry)
    return next((name for name in GameCatalog().set_list if _normalized(name) == _normalized(set_name)), None)


def add_talisman(
    result: Variant,
    raw: JsonObject,
    catalogs: D4GuidesCatalogs,
    request: ImportRequest,
    browser: BrowserTalismanSnapshot | None = None,
) -> None:
    setup = as_string_keyed_mapping(raw.get("talisman_setup"))
    if request.options.import_seals and (seal_id := setup.get("seal_id")) is not None:
        identifier = str(seal_id)
        browser_seal = browser.seals.get(identifier) if browser is not None else None
        seal = {} if browser_seal is not None else catalogs.resource("seals").get(identifier, {})
        rarity = browser_seal.rarity if browser_seal is not None else _rarity(str(seal.get("rarity") or ""))
        name = browser_seal.name if browser_seal is not None else _entry_name(seal)
        unique_name = _known_unique(name) if rarity in {ItemRarity.Unique, ItemRarity.Mythic} else None
        raw_seal_affixes = setup.get("seal_affixes")
        if not _has_affixes(raw_seal_affixes):
            raw_seal_affixes = (
                browser_seal.tooltip_lines if browser_seal is not None else seal.get("affixes") or seal.get("stats")
            )
        affixes = _affixes(
            raw_seal_affixes, GameCatalog().seal_affix_dict, request, log_unsupported=browser_seal is None
        )
        supported_unique = rarity not in {ItemRarity.Unique, ItemRarity.Mythic} or unique_name is not None
        if supported_unique and (unique_name is not None or rarity is not None or affixes):
            seal_filter = create_seal_filter(affixes, request.options.require_greater_affixes, unique_name)
            seal_filter.rarities = [rarity] if rarity is not None else []
            result.seal_filters.append(seal_filter)

    raw_charms = setup.get("charms")
    if not request.options.import_charms or not isinstance(raw_charms, Sequence) or isinstance(raw_charms, str):
        return
    raw_affixes = setup.get("charm_affixes")
    for index, raw_charm in enumerate(raw_charms):
        charm_id = raw_charm.get("id") if isinstance(raw_charm, Mapping) else raw_charm
        if charm_id is None:
            continue
        identifier = str(charm_id)
        browser_charm = browser.charms.get(identifier) if browser is not None else None
        charm = catalogs.resource("charms").get(identifier, {}) if browser_charm is None else {}
        rarity = browser_charm.rarity if browser_charm is not None else _rarity(str(charm.get("rarity") or ""))
        name = browser_charm.name if browser_charm is not None else _entry_name(charm)
        unique_name = _known_unique(name) if rarity in {ItemRarity.Unique, ItemRarity.Mythic} else None
        if rarity in {ItemRarity.Unique, ItemRarity.Mythic} and unique_name is None:
            continue
        set_name = browser_charm.set_name if browser_charm is not None else _known_set(charm, catalogs.resource("sets"))
        raw_charm_affixes = _charm_affixes(raw_affixes, index)
        if not _has_affixes(raw_charm_affixes) and browser_charm is not None:
            raw_charm_affixes = browser_charm.tooltip_lines
        affixes = _affixes(
            raw_charm_affixes, GameCatalog().charm_affix_dict, request, log_unsupported=browser_charm is None
        )
        if unique_name is None and set_name is None and rarity is None and not affixes:
            continue
        charm_filter = create_charm_filter(affixes, request.options.require_greater_affixes, unique_name, set_name)
        charm_filter.rarities = [rarity] if rarity is not None else []
        result.charm_filters.append(charm_filter)
