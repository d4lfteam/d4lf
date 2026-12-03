# Domain Context

## Glossary

### Game catalog

The localized reference data (affixes, aspects, item types, sets, sigil rule targets, tributes, tooltip terms) describing
what the game can contain, independent of encountered Items and Profiles.
_Avoid_: Dataloader, item data.

### Profile

A user-defined loot filtering configuration for one build, with at most one Paragon payload.

### Loot filter override

A profile-independent setting that disables filtering for one filterable item category. Non-Mythic items in a disabled
category are left untouched and produce no keep, junk, or statistics outcome. Every category is enabled by default.

### Filterable item category

An item group controlled by a loot filter override: Equipment, Sigils, Tributes, Seals, or Charms. Based on the
encountered item, not on profile sections.

### Mythic always-keep rule

The built-in rule that keeps Mythic items regardless of profile rules and loot filter overrides.

### Paragon payload

The Paragon overlay data stored in a profile: one imported build, possibly with several progression steps.

### Paragon progression step

One board-state snapshot within a Paragon payload.

### Paragon board

One node grid within a progression step, with a name, optional glyph, and rotation (0°/90°/180°/270°) applied before its
active nodes are recorded.

### Item rarity

common, magic, rare, legendary, unique, mythic, or set; canonical values are lowercase. Sigil rarity is derived from
affixes. For equipment, Mythic is handled exactly like Unique; Mythic seals, charms, tributes, and sigils keep their own
always-keep handling.

### Ancestral Mythic Unique

An animated tooltip border on Mythic/Unique equipment, not a separate item type or rarity.

### Transfiguration

A crafting transformation applied after an item drops; it is not part of the item's loot identity or a profile's
filter target.

### Rarity filter

A filter constraint listing the rarities a rule matches; empty matches all. Spelled `rarity`; `rarities` is accepted
only as an alias.
_Avoid_: `rarities` as the canonical key.

### Profile filename

The name of a saved imported profile, assembled by default from the selected filename parts.
_Avoid_: Build name, importer name.

### Custom profile filename

A manually entered profile filename that replaces the generated one.
_Avoid_: Custom default.

### Filename part

One selectable component of an imported profile filename: source, season, class, build title, or variant, assembled in
that order. The importer control choosing them is the filename part selector.
_Avoid_: Build name object, filename object, filename box, build name selector.

### Variant

A named alternative within an imported build.
_Avoid_: Subbuild.

### Variant identifier

A source-relative stable identity for a Variant. Variant names may be empty or duplicated and are never identities.

### Importable Variant

A Variant containing at least one supported equipment item.

### Sigil rule target

The dungeon or affix named by a sigil rule. A dungeon target scopes the rule to one dungeon; an affix target applies to
any sigil with that affix.
_Avoid_: sigil kind.

### Tribute filter

The `Tributes` profile object with a `name` list and a `rarity` list. A tribute is kept if either list matches; an empty
object keeps nothing.

### Human-like pointer movement

Automated cursor movement that travels gradually rather than repositioning instantly.
_Avoid_: Teleporting.

### Hotkey binding

A keyboard shortcut stored in a backend-independent vocabulary such as `ctrl+shift+f11`, with at least one non-modifier
key. On macOS, `cmd` and `ctrl` are distinct modifiers.
_Avoid_: Backend key spec.

### Vision mode fast

A vision mode that shows a tooltip-level keep or junk result for the hovered item without marking affixes.
_Avoid_: full tooltip level mode.

### Vision mode with highlighting

A vision mode that marks the matched affixes of the hovered item with affix markers.
_Avoid_: highlighting mode, old vision mode.

### Affix marker

The square drawn on an affix bullet by vision mode with highlighting to mark one matched affix.
_Avoid_: affix highlight, row highlight.
