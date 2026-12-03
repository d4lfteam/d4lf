from typing import TYPE_CHECKING

from src.game_data import GameCatalog
from src.perception import correct_name

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.importing.infinitybuilds.models import RawTalisman, _CatalogItem, _GearPiece, _RawAffix


def _parse_talisman_gear(talisman: RawTalisman) -> list[_GearPiece]:
    gear: list[_GearPiece] = []
    if (seal := talisman.get("seal")) is not None:
        gear.append({"kind": "talisman", "slot": "seal", "itemId": seal})
    for index, charm_id in enumerate(talisman.get("charms", [])):
        if charm_id is not None:
            gear.append(
                {
                    "kind": "talisman",
                    "slot": f"charm{index + 1}",
                    "itemId": charm_id,
                    "affixes": _parse_charm_affixes(talisman, index),
                }
            )
    return gear


def _parse_charm_affixes(talisman: RawTalisman, index: int) -> list[_RawAffix]:
    rows = zip(
        talisman["charmAffixes"][index],
        talisman["charmAffixValues"][index],
        talisman["charmAffixGreater"][index],
        strict=True,
    )
    result: list[_RawAffix] = []
    for affix_id, value, greater in rows:
        if affix_id is None:
            continue
        affix: _RawAffix = {"affixId": affix_id}
        if value is not None:
            affix["value"] = value
        if greater is True:
            affix["greater"] = True
        result.append(affix)
    return result


def _catalog_items_by_id(items: Sequence[_CatalogItem]) -> dict[str, _CatalogItem]:
    result = {item["id"]: item for item in items}
    for item in items:
        if (source_id := item.get("sourceId")) is not None:
            result[source_id.removesuffix(".itm")] = item
    return result


def _charm_set_name(label: str) -> str | None:
    _, separator, suffix = label.partition(" of ")
    candidate = correct_name(suffix) if separator else None
    return candidate if candidate in GameCatalog().set_list else None
