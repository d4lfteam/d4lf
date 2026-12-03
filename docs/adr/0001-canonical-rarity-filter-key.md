# Canonical `rarity` filter key with `rarities` alias

All rarity filters (affix, sigil, tribute) use the singular key `rarity`. Tributes previously shipped `rarities`, which
is still accepted as a validation alias so existing profiles load. Input is normalized (string to list, lowercase) and
validated against `ItemRarity` in one shared helper.

Rejected: keeping two keys for one concept, and renaming without an alias (breaks existing tribute profiles).
