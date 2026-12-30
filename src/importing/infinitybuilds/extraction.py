import json
import logging
import re
from itertools import zip_longest
from typing import TYPE_CHECKING, Literal, cast
from urllib.parse import urlencode

from src.importing.filters import affix_dict_for_item_type
from src.importing.infinitybuilds.models import ResolvedGearData
from src.importing.web import get_json_in_browser
from src.item import Affix, AffixType
from src.perception import clean_str, closest_match

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    import lxml.html
    from selenium.webdriver.remote.webdriver import WebDriver

    from src.game_data import ItemType
    from src.importing.infinitybuilds.models import (
        BuildData,
        CatalogAffix,
        GearCatalog,
        GearPiece,
        RawAffix,
        VariantData,
    )

LOGGER = logging.getLogger(__name__)
TOOLS_API_BASE_URL = "https://tools.infinitybuilds.gg/api/games/diablo4/build-data"
SCRIPT_XPATH = "//script"
NEXT_F_PUSH_REGEX = re.compile(r'^self\.__next_f\.push\(\[(?:\d+),(".*")\]\)\s*;?$', re.DOTALL)
CATALOG_ID_INSTANCE_PREFIX = re.compile(r"^(item|aspect)-\d+-")
MARKUP_REGEX = re.compile(r"\{.*?\}|\[.*?\]")
VARIANTS_KEY = '"variants":['


def _extract_build_title(raw_html_data: lxml.html.HtmlElement) -> str:
    return str(raw_html_data.xpath("string(//title)")).split("|")[0].strip()


def _extract_build_data(raw_html_data: lxml.html.HtmlElement) -> BuildData | None:
    # React Flight wraps the build data in a JSON-encoded string.
    for script in raw_html_data.xpath(SCRIPT_XPATH):
        if not script.text or "classId" not in script.text:
            continue
        match = NEXT_F_PUSH_REGEX.match(script.text.strip())
        if not match:
            continue
        content = cast("str", json.loads(match.group(1)))
        if (key_idx := content.find(VARIANTS_KEY)) == -1:
            continue
        variants, _ = json.JSONDecoder().raw_decode(content, key_idx + len(VARIANTS_KEY) - 1)
        class_id_match = re.search(r'"classId":"([a-z]+)"', content)
        return {"classId": class_id_match.group(1) if class_id_match else "", "variants": variants}
    return None


def _gear_variants(build_data: BuildData) -> list[tuple[str, VariantData]]:
    variants = [variant for variant in build_data["variants"] if variant.get("gear", [])]
    return [(str(variant.get("id") or index), variant) for index, variant in enumerate(variants)]


def _talisman_affixes(
    ids: Sequence[str | None], values: Sequence[float | None], greater: Sequence[bool | None]
) -> list[RawAffix]:
    # The site leaves out trailing values and greater flags that were never set.
    return [
        {"affixId": affix_id, "value": value or 0, "greater": is_greater is True}
        for affix_id, value, is_greater in zip_longest(ids, values, greater)
        if affix_id is not None
    ]


def _variant_gear(variant: VariantData) -> list[GearPiece]:
    talisman = variant.get("talisman")
    gear = list(variant["gear"])
    if not isinstance(talisman, dict):
        return gear
    if (seal := talisman.get("seal")) is not None:
        affixes = _talisman_affixes(
            talisman.get("sealAffixes", []), talisman.get("sealAffixValues", []), talisman.get("sealAffixGreater", [])
        )
        gear.append({"slot": "seal", "itemId": seal, "affixes": affixes})
    for index, charm_id in enumerate(talisman.get("charms", [])):
        if charm_id is None:
            continue
        affixes = _talisman_affixes(
            talisman["charmAffixes"][index], talisman["charmAffixValues"][index], talisman["charmAffixGreater"][index]
        )
        gear.append({"slot": f"charm{index + 1}", "itemId": charm_id, "affixes": affixes})
    return gear


def _canonical_catalog_id(raw_id: str) -> str:
    return CATALOG_ID_INSTANCE_PREFIX.sub(r"\1-", raw_id)


def _catalog_ids(gear: Sequence[GearPiece], key: Literal["itemId", "aspectId"]) -> str:
    return ",".join(sorted({_canonical_catalog_id(piece[key]) for piece in gear if key in piece}))


def _resolve_gear_data(driver: WebDriver, class_name: str, gear: Sequence[GearPiece]) -> ResolvedGearData:
    ids = {
        "itemIds": _catalog_ids(gear, "itemId"),
        "aspectIds": _catalog_ids(gear, "aspectId"),
        "affixIds": ",".join(sorted({affix["affixId"] for piece in gear for affix in piece.get("affixes", [])})),
    }
    params = {"classId": class_name, "mode": "view", "shape": "2", "locale": "en"} | {k: v for k, v in ids.items() if v}
    response = get_json_in_browser(driver, f"{TOOLS_API_BASE_URL}?{urlencode(params)}")
    catalog = cast("dict[str, dict[str, GearCatalog]]", response)["dataset"]["gear"]
    items = catalog.get("items", [])
    # Charms refer to their item by source ID.
    items_by_id = {item["sourceId"].removesuffix(".itm"): item for item in items if "sourceId" in item}
    items_by_id |= {item["id"]: item for item in items}
    return ResolvedGearData(
        items=items_by_id,
        aspects={aspect["id"]: aspect for aspect in catalog.get("aspects", [])},
        affixes={affix["id"]: affix for affix in catalog.get("affixes", [])},
    )


def _convert_raw_to_affixes(
    raw_affixes: Sequence[RawAffix],
    resolved_affixes: Mapping[str, CatalogAffix],
    import_greater_affixes: bool = False,
    item_type: ItemType | None = None,
) -> list[Affix]:
    result = []
    affix_dict = affix_dict_for_item_type(item_type=item_type)
    for raw_affix in raw_affixes:
        if raw_affix.get("tempered") is True:
            continue
        affix_id = raw_affix["affixId"]
        resolved_affix = resolved_affixes.get(affix_id)
        if resolved_affix is None or not (label := resolved_affix.get("label", "")):
            LOGGER.error(f"Couldn't resolve {affix_id=}")
            continue
        # The label of a set-specific seal affix leaves out the set, which our affix names start with.
        text = resolved_affix["resolvedDescription"] if "-sealaffix-set-" in affix_id else label
        matched_name = closest_match(clean_str(MARKUP_REGEX.sub("", text)), affix_dict)
        if matched_name is None:
            LOGGER.error(f"Couldn't match {label=}")
            continue
        affix_obj = Affix(name=matched_name)
        max_value = resolved_affix.get("valueRange", {}).get("max")
        rolled_max = max_value is not None and raw_affix.get("value", 0) >= max_value
        if import_greater_affixes and (
            raw_affix.get("greater") is True or (resolved_affix.get("greaterAffixEligible") is True and rolled_max)
        ):
            affix_obj.type = AffixType.greater
        result.append(affix_obj)
    return result
