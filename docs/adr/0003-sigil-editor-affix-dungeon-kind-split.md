# Sigil editor affix/dungeon kind split for global affix blacklist (#502)

The sigil editor was dungeon-first and could not author or load a global, dungeon-less affix rule, although the filter
already supports one.

## Decision

Each sigil rule has a kind, `dungeon` or `affix`, derived from its name rather than stored: a name in the `sigils.json`
dungeons map is a dungeon, anything else an affix. Dungeon rules keep the dungeon picker and condition list; affix rules
show only an affix picker, because conditions are dungeon-scoped.

## Consequences

- No profile schema change or migration.
- A name present in both pools resolves to `dungeon`; there is currently no overlap.
- Name validation checks only the combined pool, so a misclassified name is not rejected at load.
