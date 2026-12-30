from typing import TYPE_CHECKING

import pytest

from src.game_data import WEAPON_TYPES, ItemType
from src.importing import ImportOptions
from src.importing.mobalytics import MobalyticsError, filters

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


def _build(mocker, *items: JsonObject, class_name: str = "Rogue"):
    mocker.patch.object(filters, "_get_weapon_type_from_slot_tooltip", return_value=None)
    return filters.build_variant(items, class_name, ImportOptions(), mocker.Mock())


def _item(slot: str, entity_type: str, title: str, **modifiers: list[str]) -> JsonObject:
    stats = {kind: [{"id": stat_id} for stat_id in stat_ids] for kind, stat_ids in modifiers.items()}
    return {"gameSlotSlug": slot, "gameEntity": {"type": entity_type, "title": title, "modifiers": stats}}


@pytest.mark.parametrize(
    ("slot", "title", "inherents", "class_name", "expected"),
    [
        ("dual-wield-weapon-1", "Grief (1h Sword)", [], "Rogue", [ItemType.Sword]),
        ("weapon", "Grief", ["2h-axe-damage"], "Barbarian", [ItemType.Axe2H]),
        ("weapon", "Grief", [], "Barbarian", WEAPON_TYPES),
        ("offhand", "Grief", ["shield-block"], "Necromancer", [ItemType.Shield]),
        ("offhand", "Grief", [], "Druid", [ItemType.OffHandTotem]),
        ("ring-2", "Grief", [], "Druid", [ItemType.Ring]),
        ("trinket", "Grief", [], "Druid", []),
    ],
)
def test_build_variant_resolves_item_type(
    mocker, slot: str, title: str, inherents: list[str], class_name: str, expected: list[ItemType]
) -> None:
    variant = _build(mocker, _item(slot, "uniqueItems", title, implicitStats=inherents), class_name=class_name)

    [item_filter] = variant.affix_filters
    assert item_filter.unique_aspect[0].name == "grief"
    assert item_filter.item_type == expected
    assert item_filter.inherent_pool == []


def test_build_variant_keeps_inherents_of_armor(mocker) -> None:
    variant = _build(mocker, _item("boots", "items", "Boots", gearStats=["armor"], implicitStats=["movement-speed"]))

    [boots] = variant.affix_filters
    assert [affix.name for affix in boots.affix_pool[0].count] == ["armor"]
    assert [affix.name for affix in boots.inherent_pool[0].count] == ["movement_speed"]


def test_build_variant_reads_charms_before_seals(mocker) -> None:
    icon_url = "https://cdn.mobalytics.gg/charms/arms-of-arreat.png"
    charm: JsonObject = {
        "gameSlotSlug": "charm-1",
        "gameEntity": {"type": "charms", "title": "Fer", "iconUrl": icon_url},
    }

    variant = _build(mocker, _item("seal-1", "seals", "Seal", sealStats=["maximum-resolve"]), charm)

    assert variant.charm_filters[0].set == ["arms_of_arreat"]
    assert variant.seal_filters[0].affix_pool[0].count[0].name == "arms_of_arreat_maximum_resolve"


@pytest.mark.parametrize(
    ("item", "message"),
    [
        (_item("ring-1", "items", ""), "Skipping ring-1 (items) because it has no title."),
        (_item("ring-1", "aspects", "Accelerating Aspect"), "Skipping ring-1 because it had no stats provided."),
        (_item("seal-1", "seals", "Seal"), "Skipping Seal because it had no supported affixes"),
    ],
)
def test_build_variant_skips_unusable_items(mocker, caplog, item: JsonObject, message: str) -> None:
    variant = _build(mocker, item, {"gameEntity": {"type": "skills", "title": "Bash"}})

    assert variant.affix_filters == variant.seal_filters == []
    assert message in caplog.text


def test_build_variant_collects_known_aspects(mocker, caplog) -> None:
    variant = _build(
        mocker,
        _item("ring-1", "aspects", "Accelerating Aspect", gearStats=["armor"]),
        _item("ring-2", "aspects", "Unheard Of Aspect", gearStats=["armor"]),
    )

    assert variant.aspect_upgrade_filters == ["accelerating"]
    assert "Legendary aspect 'unheard_of'" in caplog.text


def test_build_variant_rejects_item_without_slot(mocker) -> None:
    with pytest.raises(MobalyticsError, match="No slot type found for Boots"):
        _build(mocker, _item("", "items", "Boots"))
