from typing import TYPE_CHECKING

import pytest

from src.game_data import WEAPON_TYPES, GameCatalog, ItemType
from src.importing import ImportOptions
from src.importing.d2core.catalog import CatalogRecord, by_key
from src.importing.d2core.equipment import _item_types, normalize_equipment
from src.importing.d2core.planner import PlannerVariant

if TYPE_CHECKING:
    from src.importing.pipeline import Variant
    from src.type_aliases import JsonObject


def _records(*records: dict[str, str]) -> dict[str, CatalogRecord]:
    return by_key([CatalogRecord.model_validate(record) for record in records])


def _normalize(
    item: JsonObject,
    *,
    affixes: dict[str, CatalogRecord] | None = None,
    uniques: dict[str, CatalogRecord] | None = None,
    aspects: dict[str, CatalogRecord] | None = None,
) -> tuple[Variant, list[tuple[str, str, str]]]:
    warnings: list[tuple[str, str, str]] = []
    variant = normalize_equipment(
        PlannerVariant.model_validate({"gear": {"0": item}}),
        class_name="Druid",
        affixes=affixes or {},
        uniques=uniques or {},
        aspects=aspects,
        options=ImportOptions(import_greater_affixes=True),
        warn=lambda *warning: warnings.append(warning),
    )
    return variant, warnings


@pytest.mark.parametrize(
    ("name", "slot", "expected"),
    [
        ("Legs", "3", [ItemType.Legs]),
        ("Two-Handed Axe", "5", [ItemType.Axe2H]),
        ("", "0", [ItemType.Helm]),
        ("Phase Blade", "5", WEAPON_TYPES),
        ("DruidOffhand", "12", [ItemType.OffHandTotem]),
        ("unknown", "99", []),
    ],
)
def test_item_types_fall_back_to_the_slot(name: str, slot: str, expected: list[ItemType]) -> None:
    assert _item_types(name, slot, "Druid") == expected


def test_item_without_type_is_reported_by_slot(mocker) -> None:
    mocker.patch("src.importing.d2core.equipment.SLOT_TYPES", {})

    variant, warnings = _normalize({"type": "rare", "itemType": "unknown"})

    assert not variant.affix_filters
    assert warnings == [("D2C-W110", "equipment", "0")]


def test_unique_uses_catalog_type_and_resolves_affixes() -> None:
    variant, warnings = _normalize(
        {
            "type": "uniqueItem",
            "key": "unique",
            "itemType": "Helm",
            "mods": [{"name": "willpower"}, {"name": "life"}, {"name": "gone"}, {"name": "tempered", "greater": True}],
        },
        affixes=_records(
            {"key": "willpower", "desc": "+[100 - 121] Willpower"},
            {"key": "life", "desc": "+[1,226 - 1,450] Maximum Life"},
            {"key": "tempered", "desc": "[11.0 - 15.0]% Resource Generation"},
        ),
        uniques=_records({"key": "unique", "name": "Harlequin Crest", "equipTypeName": "Ring"}),
    )

    [ring] = variant.affix_filters
    assert ring.item_type == [ItemType.Ring]
    assert ring.unique_aspect[0].name == "harlequin_crest"
    assert [(affix.name, affix.want_greater) for affix in ring.affix_pool[0].count] == [
        ("willpower", False),
        ("maximum_life", False),
        ("resource_generation", True),
    ]
    assert warnings == [("D2C-W110", "equipment", "gone")]


def test_unknown_unique_is_skipped() -> None:
    variant, warnings = _normalize({"type": "uniqueItem", "key": "missing", "itemType": "Helm"})

    assert not variant.affix_filters
    assert warnings == [("D2C-W110", "equipment", "missing")]


def test_rare_item_is_kept_when_all_affix_joins_fail() -> None:
    variant, _ = _normalize({"type": "rare", "key": 0, "itemType": "Helm", "mods": [{"name": "unknown-affix"}]})

    assert variant.affix_filters[0].item_type == [ItemType.Helm]
    assert not variant.affix_filters[0].affix_pool


def test_aspect_upgrades_join_the_catalog() -> None:
    aspect = GameCatalog().aspect_list[0]
    item: JsonObject = {"type": "legendary", "itemType": "Helm", "key": "aspect"}

    variant, warnings = _normalize(item, aspects=_records({"key": "aspect", "name": aspect.title()}))
    assert variant.aspect_upgrade_filters == [aspect]
    assert not warnings

    variant, warnings = _normalize(item, aspects={})
    assert variant.aspect_upgrade_filters == []
    assert warnings == [("D2C-W120", "aspect", "aspect")]
