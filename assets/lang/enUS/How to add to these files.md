These files are generated from [d4data](https://github.com/DiabloTools/d4data) and manual edits are overwritten. To
regenerate them, clone d4data and run:

```bash
uv run python -m src.tools.data_generation C:\path\to\d4data
```

Data missing from d4data goes into [src/tools/data/custom_enUS.json](/src/tools/data/custom_enUS.json): one JSON
object whose sections are named after the target file and match its structure (list or object). For example:

```json
{
    "affixes": { "mana_per_second": "mana per second" },
    "aspects": ["aspect_of_inner_calm"],
    "sigils": { "dungeons": { "aldurwood": "aldurwood" } },
    "uniques": { "harlequin_crest": { "num_inherents": 2 } }
}
```

`corrections.json` is not generated and is edited directly, for example to fix a bad TTS name for a unique.
