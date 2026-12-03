from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

from src.game_data import GameCatalog, ItemRarity
from src.importing.d2core.catalog import build_mod_affix, canonical_catalog_name
from src.importing.d2core.errors import OPTIONAL_ENTRY_JOIN, OPTIONAL_NO_OUTPUT
from src.importing.filters import create_charm_filter, create_seal_filter
from src.perception import correct_name

if TYPE_CHECKING:
    from src.importing.d2core.catalog import CatalogStore, Warn
    from src.item import Affix
    from src.profiles import CharmFilterModel, SealFilterModel
    from src.type_aliases import JsonValue


CATEGORY_TYPES = {"charm": frozenset({"charm", "horadriccharm"}), "seal": frozenset({"horadricseal", "seal"})}


def has_talisman_category(raw_variant: Mapping[str, JsonValue], category: str) -> bool:
    return any(
        isinstance(entry, Mapping) and str(entry.get("type", "")).casefold() in CATEGORY_TYPES[category]
        for entry in _charms(raw_variant)
    )


def _charms(raw_variant: Mapping[str, JsonValue]) -> list[JsonValue]:
    return cast("list[JsonValue]", raw_variant.get("charms", []))


def normalize_talismans(
    raw_variant: Mapping[str, JsonValue],
    *,
    variant_name: str,
    catalogs: CatalogStore,
    import_greater_affixes: bool,
    require_greater_affixes: bool,
    import_charms: bool,
    import_seals: bool,
    warn: Warn,
) -> tuple[list[CharmFilterModel], list[SealFilterModel]]:
    charm_filters: list[CharmFilterModel] = []
    seal_filters: list[SealFilterModel] = []
    catalog = catalogs.data.get("talisman", {})
    for raw_entry in _charms(raw_variant):
        if not isinstance(raw_entry, Mapping) or not raw_entry:
            continue
        source_entry = cast("Mapping[str, JsonValue]", raw_entry)
        source_type = str(source_entry.get("type", "")).casefold()
        category = next((name for name, types in CATEGORY_TYPES.items() if source_type in types), None)
        if category is None:
            warn(OPTIONAL_ENTRY_JOIN, variant_name, "talisman", source_type)
            continue
        is_seal = category == "seal"
        if not (import_seals if is_seal else import_charms):
            continue
        record = cast("Mapping[str, JsonValue]", catalog.get(category, {})).get(str(source_entry.get("key")))
        if not isinstance(record, Mapping):
            warn(OPTIONAL_ENTRY_JOIN, variant_name, category, str(source_entry.get("key", "unknown")))
            continue
        quality = str(source_entry.get("itemQuality", record.get("quality", ""))).casefold()
        set_key = source_entry.get("set") or record.get("set")
        if category == "charm" and bool(set_key) and quality in {"unique", "mythic"}:
            warn(OPTIONAL_ENTRY_JOIN, variant_name, category, str(source_entry.get("key", "unknown")))
            continue
        filter_model = _normalize_talisman(
            source_entry,
            record=cast("Mapping[str, JsonValue]", record),
            category=category,
            catalog=catalog,
            variant_name=variant_name,
            import_greater_affixes=import_greater_affixes,
            require_greater_affixes=require_greater_affixes,
            warn=warn,
        )
        if filter_model is None:
            warn(OPTIONAL_NO_OUTPUT, variant_name, category, str(source_entry.get("key", "unknown")))
        elif is_seal:
            seal_filters.append(cast("SealFilterModel", filter_model))
        else:
            charm_filters.append(cast("CharmFilterModel", filter_model))
    return charm_filters, seal_filters


def _normalize_talisman(
    raw_entry: Mapping[str, JsonValue],
    *,
    record: Mapping[str, JsonValue],
    category: str,
    catalog: Mapping[str, JsonValue],
    variant_name: str,
    import_greater_affixes: bool,
    require_greater_affixes: bool,
    warn: Warn,
) -> CharmFilterModel | SealFilterModel | None:
    unique_name = None
    quality = str(raw_entry.get("itemQuality", record.get("quality", ""))).casefold()
    if quality in {"unique", "mythic"}:
        unique_name = _canonical_unique(str(record.get("name", record.get("engName", ""))))
    set_name = None
    set_key = raw_entry.get("set") or record.get("set")
    if category == "charm" and bool(set_key):
        set_record = cast("Mapping[str, JsonValue]", catalog.get("itemSets", {})).get(str(set_key))
        if isinstance(set_record, Mapping):
            set_name = _canonical_set(str(set_record.get("name", set_record.get("engName", ""))))
        else:
            warn(OPTIONAL_ENTRY_JOIN, variant_name, "charm", str(set_key))
    affix_records = cast("Mapping[str, Mapping[str, Mapping[str, JsonValue]]]", catalog.get("affixes", {})).get(
        category, {}
    )
    mapping = GameCatalog().seal_affix_dict if category == "seal" else GameCatalog().charm_affix_dict
    affixes: list[Affix] = []
    raw_mods = raw_entry.get("mods", [])
    if isinstance(raw_mods, list):
        for raw_mod in raw_mods:
            if not isinstance(raw_mod, Mapping):
                continue
            key = str(raw_mod.get("name", ""))
            affix = build_mod_affix(raw_mod, affix_records.get(key), mapping, import_greater_affixes)
            if affix is None:
                warn(OPTIONAL_ENTRY_JOIN, variant_name, category, key or "unknown")
                continue
            affixes.append(affix)
    if not affixes and unique_name is None and set_name is None:
        return None
    if category == "seal":
        result = create_seal_filter(affixes=affixes, require_gas=require_greater_affixes, unique_name=unique_name)
    else:
        result = create_charm_filter(
            affixes=affixes, require_gas=require_greater_affixes, unique_name=unique_name, set_name=set_name
        )
    rarity = _rarity(quality)
    if rarity is not None:
        result.rarities = [rarity]
    return result


def _canonical_unique(raw_name: str) -> str | None:
    return canonical_catalog_name({"name": raw_name}, GameCatalog().aspect_unique_dict)


def _canonical_set(raw_name: str) -> str | None:
    normalized = correct_name(raw_name)
    return normalized if normalized in GameCatalog().set_list else None


def _rarity(raw: str) -> ItemRarity | None:
    return next((rarity for rarity in ItemRarity if rarity.value == raw or rarity.name.casefold() == raw), None)
