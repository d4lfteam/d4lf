# Game catalog is an independent dependency seam

Localized reference data was owned by Item although Profiles, Perception, Importing, and Application also consume it,
which created Item/Profiles cycles hidden behind function-local imports and lazy exports. The Game catalog
(`src.game_data`) is now its own capability: Item and Profiles depend on it, and it depends on neither. This amends
ADR-0006.

## Consequences

- Item values needed to interpret catalog entries move with the catalog when sharing them through `src.item` would
  recreate the cycle.
- Facades use ordinary imports. Function-local imports are not used to break cycles or hide optional dependencies;
  platform and optional variants are selected explicitly by composition modules.
