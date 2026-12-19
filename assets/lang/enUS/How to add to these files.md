# Updating the English game catalog

Edit [corrections.json](corrections.json) directly for TTS corrections and item type aliases. The generator
overwrites the other JSON files in this directory.

For missing game data, add an entry to [custom_enUS.json](../../../src/tools/data/custom_enUS.json). Use the
target filename without `.json` as the section name and follow that file's structure. For example, a dungeon
belongs under `sigils.dungeons`, while an aspect belongs in the `aspects` list.

## Regenerate and check

Clone [d4data](https://github.com/DiabloTools/d4data) alongside the D4LF checkout. From the D4LF root, run

```bash
uv run python -m src.tools.data_generation
git diff -- assets/lang/enUS
uv run pytest tests/tools/data_generation tests/game_data tests/profiles
```

If the checkout is elsewhere, pass its directory as the final argument to the generation command. Review the
diff for unintended removals and include the regenerated files with your changes.
