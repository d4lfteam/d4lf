# AGENTS.md - D4LF

## Project

D4LF is a Windows desktop app that filters Diablo 4 items, sigils, and tributes against user-defined YAML profiles.
It reads the game screen via screenshots and receives item text from a custom TTS DLL (`tts/`, C++) that intercepts
Diablo 4's accessibility text-to-speech. Python 3.15 via uv.

The main UI is PyQt6. In-game overlays are tkinter windows rendered above the game.

## Architecture

Item flow:

- The TTS DLL sends item text over a named pipe to `src/perception/listener.py`.
- `src/perception/parser/` parses the text into `Item` (`src/item/models.py`).
- `src/item/filter/` matches items against the profiles from `src/profiles/`.
- `src/loot/` shows keep/junk overlays (vision modes) or drives `src/automation/` to move items.

Other packages: `app` (PyQt6 shell, hotkeys), `settings` (`params.ini`), `importing` (build planner imports),
`paragon` (paragon overlay), `overlay` (info panel), `desktop` (shared tkinter UI thread), `game_data` (catalog),
`tools` (data generation, replay). Repo-specific prek hooks live in `hooks/`.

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

## Static checks

Run `prek run -a` before committing. Fix findings properly instead of disabling rules. Formatting done by the hooks is
authoritative.

## Agent skills

### Issue tracker

Issues are local markdown files under `.scratch/` (gitignored). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See
`docs/agents/triage-labels.md`.

### Domain docs

Single-context layout: `GLOSSARY.md` at the repo root and `docs/adr/` for ADRs. See `docs/agents/domain.md`.
