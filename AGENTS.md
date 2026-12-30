# AGENTS.md - D4LF

## Project

D4LF is a Windows desktop app that filters Diablo 4 items, sigils, and tributes against user-defined YAML profiles.
It reads the game screen via screenshots and receives item text from a custom TTS DLL (`tts/`, C++) that intercepts
Diablo 4's accessibility text-to-speech. Python 3.15 via uv.

The main UI is PyQt6. In-game overlays are tkinter windows rendered above the game.

## Architecture

- `src/main.py` starts the PyQt6 shell or console mode. `src/app/` owns startup and hotkeys. On macOS and Linux
  the GUI runs without the Windows backend.
- `src/perception/pipe.py` reads the TTS pipe. `src/perception/listener.py` groups lines and
  `src/perception/parser/` turns item text into an `Item` from `src/item/models.py`.
- `src/profiles/` owns YAML validation, saving, and editing. `src/importing/` converts planner builds into profiles.
  `src/item/filter/` loads active profiles and evaluates items.
- `src/loot/` shows matches or drives `src/automation/` to mark and transfer items. Both use the same slot grids.
  `src/desktop/` hosts the tkinter thread shared by loot, Paragon (`src/paragon/`) and info (`src/overlay/`) overlays.
- `src/settings/` owns `params.ini`, coordinates, and template scaling. `src/game_data/` reads the
  [generated catalog](assets/lang/enUS/How%20to%20add%20to%20these%20files.md). Screenshot replay tools live in
  `src/tools/replay/`. `src/tools/end_to_end/` drives the running game for the [benchmark](benchmark/windows-4k.md).

## Conventions

- Standalone tool, not a library. No backwards compatibility; change what's necessary.
- Runtime target is Windows. Some tests are skipped elsewhere.
- No defensive code for fringe edge cases. Handle real failures (user input, files, network, game process) once at a
  sensible boundary.
- Don't investigate super edge cases, especially during testing. Raise the concern during planning and let the user
  decide.

## Python

- No `from __future__` imports. Annotations are evaluated lazily.
- No docstrings or other standalone string literals.
- Keep comments only when they explain a non-obvious decision, constraint, or behavior. Preserve tool directives.
  Review them with `prek run --stage manual show-comments -a`.
- Prefer from-imports over fully qualified names.
- Don't prefix module names; create a package with that name instead.
- No `typing.Any`, `object` typing, or needless Protocols. Use the most specific type.
- Packages expose their public interface via `__init__.py` only.
- Tests use pytest and mirror the source layout: one test file per source file.
- At most 300 lines of code per Python file.

## Checks

Run Python commands through `uv`. Run `uv run pytest -m "not selenium" -n logical` for the local suite.
Run `prek run -a` before committing. Fix findings properly instead of disabling rules. Formatting done by the hooks is
authoritative. Repo-specific hooks live in `hooks/`.
