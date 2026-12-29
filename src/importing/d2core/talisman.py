from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemRarity
from src.importing.d2core.catalog import build_affixes, by_key
from src.importing.d2core.errors import OPTIONAL_ENTRY_JOIN, OPTIONAL_NO_OUTPUT
from src.importing.filters import create_charm_filter, create_seal_filter, is_unique_like_rarity, match_to_enum
from src.perception import correct_name

if TYPE_CHECKING:
    from src.importing.contracts import ImportOptions
    from src.importing.d2core.catalog import TalismanCatalog, Warn
    from src.importing.d2core.planner import PlannerVariant
    from src.profiles import CharmFilterModel, SealFilterModel

CATEGORIES = {"Charm": "charm", "HoradricSeal": "seal"}


def enabled_talismans(planned: PlannerVariant, options: ImportOptions) -> set[str]:
    present = {CATEGORIES.get(item.type) for item in planned.charms}
    enabled = {"charm": options.import_charms, "seal": options.import_seals}
    return {category for category, is_enabled in enabled.items() if is_enabled and category in present}


def normalize_talismans(
    planned: PlannerVariant, catalog: TalismanCatalog, options: ImportOptions, warn: Warn
) -> tuple[list[CharmFilterModel], list[SealFilterModel]]:
    charm_filters: list[CharmFilterModel] = []
    seal_filters: list[SealFilterModel] = []
    enabled = enabled_talismans(planned, options)
    records = {"charm": by_key(catalog.charm), "seal": by_key(catalog.seal)}
    affix_records = {category: by_key(affixes) for category, affixes in catalog.affixes.items()}
    known_affixes = {"charm": GameCatalog().charm_affix_dict, "seal": GameCatalog().seal_affix_dict}
    for item in planned.charms:
        category = CATEGORIES.get(item.type)
        if category is None:
            # Empty talisman slots have no type.
            if item.type:
                warn(OPTIONAL_ENTRY_JOIN, "talisman", item.type)
            continue
        if category not in enabled:
            continue
        record = records[category].get(item.key)
        if record is None:
            warn(OPTIONAL_ENTRY_JOIN, category, item.key)
            continue
        rarity = match_to_enum(ItemRarity, item.quality or record.quality)
        unique_name = correct_name(record.name) if is_unique_like_rarity(rarity) else None
        if unique_name not in GameCatalog().aspect_unique_dict:
            unique_name = None
        set_name = None
        if record.set_key in catalog.item_sets:
            set_name = correct_name(catalog.item_sets[record.set_key].name)
            if set_name not in GameCatalog().set_list:
                set_name = None
        elif record.set_key:
            warn(OPTIONAL_ENTRY_JOIN, category, record.set_key)
        affixes = build_affixes(
            item.mods,
            affix_records.get(category, {}),
            known_affixes[category],
            options.import_greater_affixes,
            lambda key, category=category: warn(OPTIONAL_ENTRY_JOIN, category, key),
        )
        if not affixes and unique_name is None and set_name is None:
            warn(OPTIONAL_NO_OUTPUT, category, item.key)
            continue
        if category == "seal":
            talisman = create_seal_filter(affixes, options.require_greater_affixes, unique_name)
            seal_filters.append(talisman)
        else:
            talisman = create_charm_filter(affixes, options.require_greater_affixes, unique_name, set_name)
            charm_filters.append(talisman)
        if rarity is not None:
            talisman.rarities = [rarity]
    return charm_filters, seal_filters
