# AGENTS.md - D4LF

## Project

D4LF is a Windows desktop app for filtering Diablo 4 items, sigils, and tributes from user-defined
profiles. It reads the game screen with screenshots and receives item text from a custom TTS DLL that
intercepts Diablo 4's accessibility text-to-speech pipeline.

The main UI is PyQt6. Game overlays are tkinter windows rendered above the game.

## Stack

Python 3.15 via uv; C++ for the TTS DLL in `tts/`.

## Architecture

Item flow:

- TTS DLL sends named-pipe text to `src/tts.py`.
- `src/item/descr/read_descr_tts.py` parses text into `Item` objects.
- `src/item/filter.py` matches items against YAML profiles.
- Scripts show keep/junk overlays or automate mouse actions.

## Conventions

- This is a standalone tool, not a library. Do not care about any backwards compatibility, do changes as necessary.
- Runtime target is Windows. Some tests are skipped outside Windows.
- Don't investigate super edge cases, especially during testing. Bring up the concern during planning stages and let the user decide.

## Tech

### Python

- Don't use from __future__ imports.
- Remember deferred annotation evaluation for type annotation.
- Python docstrings and other standalone string literals are prohibited.
- Keep comments only when they explain a non-obvious decision, constraint, or behavior. Preserve tool directives.
- Review Python comments by file and line with `prek run --stage manual show-comments -a`.

### Taste

- Prefer from imports to full qualified.
- Don't prefix files, rather create a new package with the name and omit the prefix for the modules.
- Don't do lazing typing.Any, object typing or the introduction of needles Protocols. Use the most specific type.
- In packages expose the public interface via __init__.py only.
- The unit tests should mirror the structure of the code, so a test file should correspond to a source file.
- We use pytest for testing, so don't do any importing of unittest or other testing frameworks.
- No more than 300 lines of code in Python files.

### Static Code Checkers

prek is used to wrap several different formaters and checkers.
Run "prek run -a" before committing to make sure all checks pass.
Don't just disable the rules, they are enabled for a reason. Fix the findings properly.
Don't change formatting changes done by the hooks, they are authorative.

## Agent skills

### Issue tracker

Issues are tracked as local markdown files under `.scratch/` in this repository. See `docs/agents/issue-tracker.md`.

### Triage labels

Using the default triage vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout: `GLOSSARY.md` at the repository root and `docs/adr/` for ADRs. See `docs/agents/domain.md`.
