import pytest

from src.importing.d4guides.talisman import TalismanCatalog


@pytest.fixture
def d4guides_build():
    return {
        "success": True,
        "data": {
            "class_name": "Necromancer",
            "title": "Golem",
            "season": 16,
            "variants": [
                {
                    "id": 1,
                    "slug": "midgame",
                    "name": "Midgame",
                    "gear_setup": {
                        "_weaponMode": "1h",
                        "2": {
                            "itemName": "Aspect of Disobedience",
                            "itemRarity": "legendary",
                            "aspectName": "Aspect of Disobedience",
                            "stats": [
                                {"text": "Maximum Life", "ga": True},
                                {"text": "Primary Core Stat", "ga": False},
                                {"text": "Armor", "ga": False},
                                {"text": "Unsupported Seasonal Power", "ga": False},
                            ],
                        },
                    },
                    "paragon_setup": [],
                    "talisman_setup": {"seal_id": None, "charms": [], "charm_affixes": []},
                },
                {
                    "id": 2,
                    "slug": "endgame",
                    "name": "Endgame",
                    "gear_setup": {
                        "1": {
                            "itemName": "Unknown Seasonal Crown",
                            "itemRarity": "unique",
                            "aspectName": None,
                            "stats": [{"text": "Armor", "ga": False}],
                        },
                        "9": {
                            "itemName": "Aspect of Reanimation",
                            "itemRarity": "legendary",
                            "aspectName": "Aspect of Reanimation",
                            "stats": [
                                {"text": "Maximum Life", "ga": False},
                                {"text": "Intelligence", "ga": False},
                                {"text": "Weapon Damage", "ga": True},
                            ],
                        },
                        "10": {
                            "itemName": "Lidless Wall",
                            "itemRarity": "mythic_unique",
                            "aspectName": None,
                            "stats": [{"text": "Maximum Life", "ga": False}],
                        },
                    },
                    "paragon_setup": [
                        {"boardName": "Starter", "rotation": 0, "glyphName": "Mage", "allocatedNodes": ["13,10"]}
                    ],
                    "talisman_setup": {"seal_id": 8, "charms": [261], "charm_affixes": []},
                },
            ],
        },
    }


@pytest.fixture
def talisman_catalog() -> TalismanCatalog:
    return TalismanCatalog(
        seals={
            1: {"id": 1, "name": "Ancestral Horadric Seal", "rarity": "legendary"},
            5: {"id": 5, "name": "Mythic Unique Horadric Seal", "rarity": "mythic_unique"},
            8: {"id": 8, "name": "Seal of the Diamond Mind", "rarity": "mythic_unique"},
        },
        charms={
            66: {"id": 66, "name": "Phoba of the Black Shroud", "rarity": "set", "set_id": 14},
            67: {"id": 67, "name": "Unknown Seasonal Set Charm", "rarity": "set", "set_id": 99},
            261: {"id": 261, "name": "Bloodless Scream", "rarity": "unique", "set_id": None},
            999: {"id": 999, "name": "Unknown Seasonal Charm", "rarity": "unique", "set_id": None},
        },
        sets={14: "peace_of_the_black_shroud"},
    )
