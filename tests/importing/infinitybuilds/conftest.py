from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


@pytest.fixture
def unknown_unique_catalog() -> JsonObject:
    return {
        "dataset": {
            "gear": {
                "items": [
                    {
                        "id": "item-unknown-unique-helm",
                        "label": "Mythic Helm Of The Unreleased Season",
                        "rarity": "mythic",
                        "slot": "Helm",
                    },
                    {"id": "item-known-unique-ring", "label": "Stone of Jordan", "rarity": "unique", "slot": "Ring"},
                ],
                "aspects": [],
                "affixes": [{"id": "affix-damage", "label": "Damage", "greaterAffixEligible": False}],
            }
        }
    }


@pytest.fixture
def talisman_catalog() -> JsonObject:
    return {
        "dataset": {
            "gear": {
                "items": [
                    {"id": "item-chest", "label": "Chest", "rarity": "legendary", "slot": "Chest Armor"},
                    {
                        "id": "item-talisman-charm-set-barb-01-03-itm",
                        "sourceId": "Talisman_Charm_Set_Barb_01_03.itm",
                        "label": "Mlor of Sescheron's Fury",
                        "rarity": "normal",
                        "slot": "Charm",
                    },
                    {
                        "id": "item-talisman-charm-unique-s05-bsk-gloves-unique-generic-001-itm",
                        "sourceId": "Talisman_Charm_Unique_S05_BSK_Gloves_Unique_Generic_001.itm",
                        "label": "Endurant Faith",
                        "rarity": "unique",
                        "slot": "Charm",
                    },
                    {
                        "id": "item-talisman-seal-qst-skovos-atanos-mephisto-itm",
                        "sourceId": "Talisman_Seal_QST_Skovos_Atanos_Mephisto.itm",
                        "label": "Legendary Horadric Seal",
                        "rarity": "legendary",
                        "slot": "Horadric Seal",
                    },
                ],
                "aspects": [],
                "affixes": [
                    {"id": "affix-armor", "label": "Armor", "greaterAffixEligible": False},
                    {"id": "affix-charm-all-stats", "label": "All Stats", "greaterAffixEligible": False},
                ],
            }
        }
    }
