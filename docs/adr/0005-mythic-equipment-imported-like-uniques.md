# Mythic equipment is imported and filtered exactly like Unique equipment

A Mythic is mechanically a Unique with a different rarity, and the filter engine already treated them the same.
Importers, however, discarded mythic affixes and collected mythics into one name-only `Mythics` filter with no item
type or affix matching.

## Decision

For equipment, importers treat unique and mythic as one case: `uniqueAspect` from the item name, normal `itemType`, and
affix pools from parsed affixes. An item without parsed affixes is still kept by its unique aspect. Seals, charms,
tributes, and sigils keep their separate mythic handling, and the equipment mythic always-keep fallback remains as a
safety net.

## Consequences

Imported profiles filter mythic equipment on its actual stats. Old profiles with a `Mythics` section still load.
