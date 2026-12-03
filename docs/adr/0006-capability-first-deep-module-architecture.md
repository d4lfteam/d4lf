# Capability-first deep-module architecture

D4LF is organized into capability packages instead of technical layers. Each capability owns its behavior and exposes
a small facade from its `__init__.py`. Privacy comes from package ownership and facade imports, not from leading
underscores; implementation modules use descriptive, non-prefixed names.

## Decision

| Capability   | Package facade                | External contract                                                                                |
| ------------ | ----------------------------- | ------------------------------------------------------------------------------------------------ |
| Game catalog | `src.game_data`               | Localized Diablo 4 reference values and lookup data shared by Items and Profiles.                |
| Item         | `src.item`, `src.item.filter` | Encountered Item values and rules at the root; keep/junk evaluation at the explicit filter seam. |
| Profiles     | `src.profiles`                | Profile documents and `ProfileSession` load, save, validation, and result types.                 |
| Settings     | `src.settings`                | Typed settings, persistence, reload decisions, coordinates, and hotkey bindings.                 |
| Importing    | `src.importing`               | A normalized import request and result, source selection, and filename assembly.                 |
| Perception   | `src.perception`              | Item-text acquisition and parsing, screenshot capture, tooltip location, and image diagnostics.  |
| Paragon      | `src.paragon`                 | Paragon payload transformation, selection, and overlay control.                                  |
| Automation   | `src.automation`              | Game-window access, hotkeys, pointer movement, and inventory, stash, and vendor actions.         |
| Loot         | `src.loot`                    | Filtering-mode lifecycle and orchestration through capability interfaces.                        |
| Overlay      | `src.overlay`                 | Session statistics, boss-overlay lifecycle, updates, and positioning.                            |
| Desktop      | `src.desktop`                 | Shared Qt/Tk primitives, dialogs, themes, activity logging, and UI-thread dispatch.              |
| Application  | `src.app`                     | Composition, startup, logging, update checks, and shutdown.                                      |
| Tools        | `src.tools`                   | Replay and data-generation entry points.                                                         |

`src.main` is the executable entry point, not an API.

Import rules, applying to production code, tests, patch targets, build configuration, and dynamic Windows imports:

- Every package and subpackage exposes its interface from `__init__.py`; callers never import implementation paths.
- Across capabilities, only the capability root facade may be imported, except for these documented subpackage seams:
  `src.item.filter`, `src.profiles.ui`, `src.settings.hotkeys`, `src.settings.ui`, `src.desktop.widgets`,
  `src.desktop.activity`, `src.desktop.themes`, and `src.paragon.overlay`.
- Application composition wires capability facades together. Cross-capability integration tests may compose facades;
  focused unit tests may import implementation modules only within the capability under test.
- Root facades export behavior and domain result types, not widgets, implementation classes, or service locators. A
  facade grows only when a second capability has a concrete use.
- Capability-specific GUI stays in its capability; `src.desktop` holds only primitives with multiple consumers.
- Importing `src.settings` stays headless: no Qt and no input adapter. Runtime hotkeys and the settings window live in
  the `hotkeys` and `ui` subpackages.
- Item evaluation is in `src.item.filter` so Perception can use Item values without importing Profiles.
- The unit-test tree mirrors the source tree: `__init__.py` maps to `init_test.py`, each module to `<module>_test.py`.
- Every Python file under `src` and `tests` has at most 300 lines of code, enforced by the `check_lines` prek hook.

## Seam choices

| Seam       | Chosen design                                                                                                                 | Rejected design                                                                                     |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Importing  | An `ImportSource` takes a normalized request and returns one result with the selected variant, profile, and optional Paragon. | Source-specific results, with callers coordinating retries, browser setup, conversion, and Paragon. |
| Perception | Small query-oriented operations returning typed results; Windows and no-op backends are real adapters.                        | One mutable catch-all perception service with mode switches.                                        |
| Overlay    | A lifecycle port for creation, update, visibility, positioning, and close; rendering stays private.                           | Callers reaching a global Tk overlay directly.                                                      |
| Desktop    | Capability UI stays with its capability; Desktop provides only shared primitives.                                             | One generic GUI package holding all windows.                                                        |

These seams are narrow, typed ports around demonstrated variation. They do not authorize speculative interfaces,
compatibility forwarding modules, or a registry layer.

## Consequences

- Moves update every import, patch target, build reference, and dynamic import; no old-path compatibility modules are
  kept.
- New code is placed by capability ownership rather than in new technical buckets.
