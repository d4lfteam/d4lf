from typing import TYPE_CHECKING

from src.game_data import ItemRarity
from src.importing import ImportOptions
from src.importing.d2core.catalog import TalismanCatalog
from src.importing.d2core.planner import PlannerVariant
from src.importing.d2core.talisman import normalize_talismans

if TYPE_CHECKING:
    from src.profiles import CharmFilterModel, SealFilterModel
    from src.type_aliases import JsonValue

CATALOG = TalismanCatalog.model_validate(
    {
        "charm": [
            {"key": "charm", "name": "Charm"},
            {"key": "unique", "name": "Endurant Faith", "quality": "Unique"},
            {"key": "orphan", "name": "Orphan", "set": "missing-set"},
            {"key": "unknown-set", "name": "Charm", "set": "unknown-set"},
        ],
        "seal": [{"key": "seal", "name": "Seal"}],
        "itemSets": {"unknown-set": {"name": "Not A Set"}},
        "affixes": {"charm": [{"key": "stats", "desc": "All Stats"}]},
    }
)


def _normalize(
    *talismans: JsonValue, import_seals: bool = True
) -> tuple[list[CharmFilterModel], list[SealFilterModel], list[tuple[str, str, str]]]:
    warnings: list[tuple[str, str, str]] = []
    charms, seals = normalize_talismans(
        PlannerVariant.model_validate({"charms": talismans}),
        CATALOG,
        ImportOptions(import_seals=import_seals),
        lambda *warning: warnings.append(warning),
    )
    return charms, seals, warnings


def test_disabled_talisman_category_and_empty_slots_are_silent() -> None:
    charms, seals, warnings = _normalize(
        {"type": "Charm", "key": "charm", "mods": [{"name": "stats"}]},
        {"type": "HoradricSeal", "key": "seal"},
        {},
        import_seals=False,
    )

    assert [charm.affix_pool[0].count[0].name for charm in charms] == ["all_stats"]
    assert not seals
    assert not warnings


def test_unique_charm_keeps_its_aspect_and_rarity() -> None:
    [charm], _, warnings = _normalize({"type": "Charm", "key": "unique"})

    assert charm.unique_aspect[0].name == "endurant_faith"
    assert charm.rarities == [ItemRarity.Unique]
    assert not warnings


def test_unusable_talismans_are_reported() -> None:
    charms, seals, warnings = _normalize(
        {"type": "skill", "key": "charm"},
        {"type": "Charm", "key": "missing"},
        {"type": "Charm", "key": "orphan"},
        {"type": "Charm", "key": "unknown-set"},
        {"type": "HoradricSeal", "key": "seal", "mods": [{"name": "unknown"}]},
    )

    assert not charms
    assert not seals
    assert warnings == [
        ("D2C-W120", "talisman", "skill"),
        ("D2C-W120", "charm", "missing"),
        ("D2C-W120", "charm", "missing-set"),
        ("D2C-W122", "charm", "orphan"),
        ("D2C-W122", "charm", "unknown-set"),
        ("D2C-W120", "seal", "unknown"),
        ("D2C-W122", "seal", "seal"),
    ]
