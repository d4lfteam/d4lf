from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


@pytest.fixture
def d4guides_payloads() -> dict[str, JsonObject]:
    talisman_data = {
        "charms": [
            {"charm_id": "charm-unique", "name": "Endurant Faith", "rarity": "unique"},
            {"charm_id": "charm-set", "name": "Set Charm", "rarity": "set", "set_id": "set-1"},
        ],
        "seals": [{"name": "Doombringer", "rarity": "unique", "seal_id": "seal-1"}],
        "sets": [{"name": "Sescheron's Fury", "set_id": "set-1"}],
    }
    return {
        "leveling": {
            "success": True,
            "data": {
                "id": "leveling-build",
                "season": "11",
                "title": "Minionmancer Leveling",
                "variants": [
                    {
                        "id": "leveling",
                        "name": "Leveling",
                        "gear_setup": {
                            "1": {
                                "aspectName": "of_reanimation",
                                "itemName": "Rare Helm",
                                "itemRarity": "rare",
                                "stats": [
                                    {"ga": True, "text": "+[120] Armor"},
                                    {"ga": False, "text": "Primary Core Stat"},
                                    {"ga": False, "text": "Maximum Life"},
                                    {"ga": True, "text": "Unsupported Seasonal Power"},
                                ],
                            },
                            "9": {
                                "itemName": "Wand",
                                "itemRarity": "legendary",
                                "stats": [{"ga": False, "text": "Golem Damage"}],
                            },
                        },
                        "paragon_setup": {},
                        "talisman_setup": {},
                    }
                ],
            },
        },
        "endgame": {
            "success": True,
            "data": {
                "class_id": 3,
                "id": "endgame-build",
                "season": "11",
                "title": "Golem Endgame",
                "variants": [
                    {
                        "id": "midgame",
                        "slug": "midgame",
                        "name": "Midgame",
                        "gear_setup": {
                            "1": {
                                "itemName": "Unknown Seasonal Crown",
                                "itemRarity": "unique",
                                "stats": [{"ga": False, "text": "Armor"}],
                            },
                            "2": {
                                "itemName": "Rare Chest Armor",
                                "itemRarity": "rare",
                                "stats": [{"ga": False, "text": "Maximum Life"}],
                            },
                        },
                        "paragon_setup": {},
                        "talisman_setup": {},
                    },
                    {
                        "id": "endgame",
                        "slug": "default",
                        "name": "Endgame",
                        "gear_setup": {
                            "10": {
                                "itemId": 1577,
                                "itemName": "Lidless Wall",
                                "itemRarity": "mythic_unique",
                                "stats": [{"ga": False, "text": "20.0% Block Chance"}],
                            },
                            "7": {"itemName": "Ring of Mendeln", "itemRarity": "unique", "stats": []},
                            "9": {
                                "itemId": 1453,
                                "itemName": "Mace of King Leoric",
                                "itemRarity": "unique",
                                "stats": [{"ga": False, "text": "Weapon Damage"}],
                            },
                        },
                        "paragon_setup": {
                            "boards": [
                                {
                                    "allocatedNodes": ["0,5", "bad"],
                                    "boardId": "starter-id",
                                    "boardName": "Starter",
                                    "glyphId": "glyph-id",
                                    "glyphName": "Exploit",
                                    "rotation": 0,
                                },
                                {
                                    "allocatedNodes": ["0,5"],
                                    "boardId": "golem-id",
                                    "boardName": "Cult Leader",
                                    "glyphId": "",
                                    "glyphName": "",
                                    "rotation": 90,
                                },
                            ]
                        },
                        "talisman_setup": {
                            "charm_affixes": [[], [{"ga": False, "name": "All Stats"}]],
                            "charms": ["charm-unique", "charm-set"],
                            "seal_affixes": [{"ga": True, "text": "Maximum Life"}],
                            "seal_id": "seal-1",
                        },
                    },
                ],
            },
        },
        "talisman": talisman_data,
        "items": {"success": True, "data": [{"gear_slot_id": 13, "id": 1577, "name": "Lidless Wall"}]},
    }
