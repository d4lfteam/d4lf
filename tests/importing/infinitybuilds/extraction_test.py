import json
from typing import TYPE_CHECKING

import lxml.html

from src.game_data import ItemType
from src.importing.infinitybuilds.extraction import (
    _convert_raw_to_affixes,
    _extract_build_data,
    _extract_build_title,
    _resolve_gear_data,
    _variant_gear,
)
from src.item import AffixType

if TYPE_CHECKING:
    from src.importing.infinitybuilds.models import CatalogAffix, GearPiece, RawAffix


def test_extract_build_title_reads_page_before_pipe_separator() -> None:
    page = lxml.html.fromstring("<html><head><title>Whirlwind Barb | InfinityBuilds</title></head></html>")

    assert _extract_build_title(page) == "Whirlwind Barb"


def test_extract_build_data_parses_the_flight_chunk() -> None:
    build = {"classId": "barbarian", "variants": [{"id": "v-1", "gear": [{"slot": "helm", "itemId": "item-1"}]}]}
    chunk = json.dumps(json.dumps(build | {"other": []}, separators=(",", ":")))
    page = lxml.html.fromstring(
        f"<html><script>classId</script><script>self.__next_f.push([1,{chunk}])</script></html>"
    )

    assert _extract_build_data(page) == build


def test_extract_build_data_returns_none_when_no_matching_script() -> None:
    page = lxml.html.fromstring("<html><script>console.log('nothing here')</script></html>")

    assert _extract_build_data(page) is None


def test_variant_gear_includes_talismans() -> None:
    helm: GearPiece = {"slot": "helm", "itemId": "item-1"}

    gear = _variant_gear(
        {
            "gear": [helm],
            "talisman": {
                "seal": "item-1128-seal",
                "sealAffixes": [None, "affix-damage", "affix-armor", None],
                "sealAffixValues": [None, 5, None, None],
                "sealAffixGreater": [None, True],
                "charms": [None, "Talisman_Charm_Set_Barb_01_03"],
                "charmAffixes": [["unused"], ["affix-all-stats", None]],
                "charmAffixValues": [[None], [100, None]],
                "charmAffixGreater": [[None], [True, None]],
            },
        }
    )

    assert gear == [
        helm,
        {
            "slot": "seal",
            "itemId": "item-1128-seal",
            "affixes": [
                {"affixId": "affix-damage", "value": 5, "greater": True},
                {"affixId": "affix-armor", "value": 0, "greater": False},
            ],
        },
        {
            "slot": "charm2",
            "itemId": "Talisman_Charm_Set_Barb_01_03",
            "affixes": [{"affixId": "affix-all-stats", "value": 100, "greater": True}],
        },
    ]
    assert _variant_gear({"gear": [helm], "talisman": "$undefined"}) == [helm]


def test_convert_raw_to_affixes_skips_tempered_and_marks_maximum_rolls_as_greater(caplog) -> None:
    raw_affixes: list[RawAffix] = [
        {"affixId": "strength", "value": 100},
        {"affixId": "armor", "value": 99},
        {"affixId": "life", "value": 1, "greater": True},
        {"affixId": "tempered", "value": 100, "tempered": True},
        {"affixId": "unresolved"},
    ]
    eligible: CatalogAffix = {"greaterAffixEligible": True, "valueRange": {"max": 100}}
    resolved: dict[str, CatalogAffix] = {
        "strength": {"label": "Strength", **eligible},
        "armor": {"label": "Armor", **eligible},
        "life": {"label": "Maximum Life"},
        "tempered": {"label": "Physical Damage"},
    }

    affixes = _convert_raw_to_affixes(raw_affixes, resolved, import_greater_affixes=True)

    assert [(affix.name, affix.type) for affix in affixes] == [
        ("strength", AffixType.greater),
        ("armor", AffixType.normal),
        ("maximum_life", AffixType.greater),
    ]
    assert caplog.messages == ["Couldn't resolve affix_id='unresolved'"]


def test_set_specific_seal_affixes_are_matched_with_their_set() -> None:
    affix_id = "affix-talisman-sealaffix-set-sorcerer-03-lightningdamage"
    description = "{c_set}Cain's Wild Lighting{/c}:\n+{c_number}[x7% - x10%]{/c} {c_important}Lightning{/c} Damage"
    catalog: dict[str, CatalogAffix] = {
        affix_id: {"id": affix_id, "label": "Lightning Damage", "resolvedDescription": description}
    }

    [affix] = _convert_raw_to_affixes([{"affixId": affix_id}], catalog, item_type=ItemType.HoradricSeal)

    assert affix.name == "cains_wild_lightning_lightning_damage"


def test_resolve_gear_data_queries_unique_sorted_ids_and_indexes_source_ids(mocker) -> None:
    gear: list[GearPiece] = [
        {"itemId": "item-2", "affixes": [{"affixId": "affix-1"}]},
        {"itemId": "item-17-1", "aspectId": "aspect-1", "affixes": [{"affixId": "affix-2"}, {"affixId": "affix-1"}]},
    ]
    item = {"id": "item-1", "sourceId": "Talisman_Charm.itm", "label": "Item One"}
    sourceless = {"id": "item-2", "label": "Item Two"}
    aspect = {"id": "aspect-1", "label": "Aspect One"}
    affix = {"id": "affix-1", "label": "Affix One"}
    get_json = mocker.patch(
        "src.importing.infinitybuilds.extraction.get_json_in_browser",
        return_value={"dataset": {"gear": {"items": [item, sourceless], "aspects": [aspect], "affixes": [affix]}}},
    )

    resolved = _resolve_gear_data(mocker.Mock(), "barbarian", gear)

    query = get_json.call_args.args[1].partition("?")[2]
    assert query.split("&") == [
        "classId=barbarian",
        "mode=view",
        "shape=2",
        "locale=en",
        "itemIds=item-1%2Citem-2",
        "aspectIds=aspect-1",
        "affixIds=affix-1%2Caffix-2",
    ]
    assert resolved.items == {"item-1": item, "Talisman_Charm": item, "item-2": sourceless}
    assert resolved.aspects == {"aspect-1": aspect}
    assert resolved.affixes == {"affix-1": affix}
