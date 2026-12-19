# ![logo](assets/logo.png)

D4LF is a Windows loot filter for Diablo 4. Preview matches as you hover over items, or run the filter on your
inventory and stash to mark items automatically.
For questions, feature requests, or bug reports, join the [discord](https://discord.gg/YyzaPhAN6T) or open a GitHub issue.
To support the project, see [Ko-fi](https://ko-fi.com/d4lfteam).

![sample](assets/thumbnail.jpg)

## Features

- Filter equipment by item type, rarity, item power, affixes, roll values, and greater affixes
- Filter uniques by aspect value, seals and charms by affixes, rarity, set, or unique aspect
- Filter sigils by location, affix, and rarity; tributes by name or rarity
- Move items between stash and inventory
- Import profiles and Paragon boards from Maxroll, Mobalytics, D4Builds, D4Guides, InfinityBuilds, and d2core
- Info panel overlay for world events and session gold/experience statistics
- Supports all aspect ratios between 16:10 and 21:9

## How to Setup

### Installation

1. Download and extract the latest `.zip` from the [releases](https://github.com/d4lfteam/d4lf/releases).
1. Find your Diablo IV directory (Battle.net: gear icon next to Play > "Show in Explorer"; Steam: right-click the game >
   Manage > Browse local files).
1. Run `install_dll.cmd` from the d4lf directory. Grant administrator permissions, enter your Diablo IV path, and allow
   the certificate installation. See [TTS](#tts).
1. Run `d4lf.exe` and import a profile from a build planner, or create one with the profile editor (see
   [Profiles](#profiles)).
1. In Settings > Profiles, check the profiles you want to use.
1. Configure the [game settings](#game-settings) and start Diablo 4.
1. Vision mode starts automatically by default; **F9** toggles it on or off. Hover over a few items to check your profile.
1. Press **F11** to run the automatic filter. It skips items already marked as junk or favorites and marks
   unmatched items as junk according to your loot settings. With the stash open, it checks the configured tabs
   before your inventory.

See Settings > Hotkeys for the full list. Settings > Automation > Vision Mode Only disables automatic filtering
and item transfers.

### Game Settings

- Game language: English
- Options > Gameplay > Gameplay > Advanced Tooltip Information: enabled. Without it, item parsing is unreliable and
  there is no warning.
- Graphics > Font scale: small or medium
- HDR: disabled
- Options > Accessibility > Use Screen Reader and 3rd Party Screen Reader: enabled. The voice stops once the DLL is
  installed.

### Common problems

- **"TTS connection has not been made yet."** The DLL is installed but Diablo 4 cannot connect to it. Set
  `Diablo IV.exe` to run as administrator (Properties > Compatibility). If that does not help, also run Steam or
  Battle.net as administrator and launch the game through it.
- **Settings fail to load or the GUI crashes on start.** Delete `params.ini` in `C:/Users/<WINDOWS_USER>/.d4lf/` and
  reconfigure through the Settings window.
- **Mouse control does not work.** Run D4LF as administrator, or enable Settings > Automation > Vision Mode Only.

### TTS

Diablo 4 uses the Tolk TTS library, which loads third-party screen reader DLLs. D4LF's DLL (`saapi64.dll`) forwards
item text to D4LF instead of reading it aloud. The DLL must be signed for Diablo 4 to load it; `install_dll.cmd`
copies it to the game directory, downloads `signtool`, and signs it.

## GUI

`d4lf.exe` runs the filter and hosts all configuration. `d4lf-consoleonly.bat` runs without the GUI.

- **Profile Importer:** paste a build URL from Maxroll, Mobalytics, D4Builds, D4Guides, InfinityBuilds, or d2core. Hover an option
  for details. InfinityBuilds imports always use Google Chrome, which must be installed, because only Chrome gets past
  the site's Cloudflare protection.
  D4Guides requires Google Chrome to be installed when **Import Seals** or **Import Charms** is enabled, regardless of
  the **Browser** setting. With both options disabled, D4Guides imports do not require Chrome.
- **Settings:** every setting is described in the window. Notable ones:
  - *Profiles:* activate and reorder profiles. Vision mode with highlighting shows markers for the top profile.
  - *Loot Behavior:* handling for unmatched uniques, aspects, and cosmetics, plus Filter Equipment / Sigils / Tributes /
    Seals / Charms. A disabled category leaves non-Mythic items untouched.
  - *Stash & Transfer:* set Max Stash Tabs to 6 if you own no expansion. All stash tabs must be unlocked.
  - *UI & Theme:* theme and vision mode type. `highlight_matches` marks matched affixes on the tooltip by reading the
    screen. `fast` shows the result immediately, also works with controllers, and can be repositioned with
    Advanced > Fast Vision Mode Coordinates.
- **Profile Editor (beta):** edit all profile sections described below.

![Settings Window](assets/readme/settings.png)

| `highlight_matches`                                                           | `fast`                                              |
| ----------------------------------------------------------------------------- | --------------------------------------------------- |
| ![Settings - Highlight Matches](assets/readme/settings-highlight_matches.jpg) | ![Settings - Fast](assets/readme/settings-fast.jpg) |

## Profiles

Profiles are YAML files in `C:/Users/<WINDOWS_USER>/.d4lf/profiles`, where imported profiles are saved automatically. Profiles are validated on startup and errors explain what is wrong.

A match in any active profile keeps the item. Loot Behavior controls how D4LF handles unmatched uniques, aspect
upgrades, and cosmetics. Mythics are always kept. If no active profile filters sigils or tributes, D4LF keeps all
items in that category.

Names in profiles are lowercase with spaces replaced by underscores. Valid names are in
[assets/lang/enUS](assets/lang/enUS): `affixes.json`, `aspects.json`, `uniques.json`, `item_types.json`,
`sigils.json`, `tributes.json`, `seals_affixes.json`, `charms_affixes.json`, and `sets.json`. Valid rarities are
`common`, `magic`, `rare`, `legendary`, `unique`, `mythic`, and `set`.

### Affixes

`Affixes` is a list of named filters. Each filter can combine:

| Key                    | Meaning                                                                                          |
| ---------------------- | ------------------------------------------------------------------------------------------------ |
| `itemType`             | One item type or a list                                                                          |
| `rarity`               | One rarity or a list; omitted matches all                                                        |
| `minPower`             | Minimum item power                                                                               |
| `minGreaterAffixCount` | Minimum number of greater affixes on the item                                                    |
| `affixPool`            | List of `count` groups; every group must match                                                   |
| `inherentPool`         | Like `affixPool`, but matched against inherent affixes                                           |
| `uniqueAspect`         | List of uniques (`name`, optional `value` or `minPercentOfAspect`); the item must be one of them |

A `count` group lists affixes and optional `minCount`/`maxCount` (omit both to require every listed affix).
Each affix has a `name`. You can use `want_greater` alongside either `value` or `minPercentOfAffix`.

- `value`: minimum roll. When lower is better for that affix, it is a maximum instead.
- `minPercentOfAffix`: minimum position in the roll range, for example 50 keeps strength 125+ when the range is
  100-150. Greater affixes always pass.
- `want_greater: true`: see [Greater affixes](#greater-affixes).

```yaml
Affixes:
  # Chest armor or pants with item power 800+ and at least 3 of these affixes
  - NiceArmor:
      itemType: [chest armor, pants]
      minPower: 800
      affixPool:
        - count:
            - { name: dexterity, value: 33 }
            - { name: damage_reduction }
            - { name: lucky_hit_chance }
            - { name: armor, minPercentOfAffix: 70 }
            - { name: maximum_life }
          minCount: 3

  # Boots with movement speed, one resistance, and an evade inherent
  - ResBoots:
      itemType: boots
      inherentPool:
        - count:
            - { name: maximum_evade_charges }
            - { name: attacks_reduce_evades_cooldown_by_seconds }
          minCount: 1
      affixPool:
        - count:
            - { name: movement_speed, value: 16 }
        - count:
            - { name: cold_resistance }
            - { name: fire_resistance }
            - { name: lightning_resistance }
          minCount: 1

  # Penitent Greaves with movement speed and an aspect roll in the top half
  - GreatUniqueBoots:
      affixPool:
        - count:
            - { name: movement_speed }
      uniqueAspect:
        - name: penitent_greaves
          minPercentOfAspect: 50

  # Rare craft bases only; a legendary with the same affixes is not kept
  - RareCraftBase:
      itemType: chest armor
      rarity: rare
      affixPool:
        - count:
            - { name: maximum_life }
            - { name: total_armor }

  # Every item with item power 900+
  - HighPower:
      minPower: 900
```

### Greater affixes

`minGreaterAffixCount` counts greater affixes anywhere on the item. To require specific affixes to be greater, mark
them `want_greater: true` (the "Greater" checkbox in the editor; "Include GAs" in the importer). `want_greater` only
applies when `minGreaterAffixCount` is above 0:

- If `minGreaterAffixCount` is at most the number of `want_greater` affixes, at least that many of them must be greater.
- If it is higher, all matched `want_greater` affixes must be greater; flagged affixes may still be absent if
  `minCount` allows it.

```yaml
Affixes:
  # movement_speed or maximum_life must be greater; a greater strength does not count
  - GaBoots:
      itemType: boots
      minGreaterAffixCount: 1
      affixPool:
        - count:
            - { name: movement_speed, want_greater: true }
            - { name: maximum_life, want_greater: true }
            - { name: strength }
          minCount: 2
```

### Seals and Charms

`Seals` and `Charms` are lists of named filters supporting `rarity`, `minGreaterAffixCount`, `affixPool`, and
`uniqueAspect` (mythic seals, unique charms). `Charms` also support `set`, a list of charm set names.

```yaml
Seals:
  - UtilitySeal:
      affixPool:
        - count:
            - { name: cooldown_reduction }
            - { name: charm_slot }
          minCount: 1
Charms:
  - DenMotherSet:
      set: [might_of_the_den_mother]
  - ArreatsBearing:
      uniqueAspect:
        - name: arreats_bearing
```

### AspectUpgrades

`AspectUpgrades` lists legendary aspects to favorite and highlight in orange when the item is a codex upgrade. It only
applies to items no other filter keeps and respects the `mark_as_favorite` setting. Other aspects are handled by the
Aspect Upgrade Handling setting.

```yaml
AspectUpgrades: [of_singed_extremities, snowveiled]
```

### Sigils

`Sigils` has `blacklist` and `whitelist` lists of locations or affixes, an optional `priority` (`blacklist` by default),
and an optional `rarity`. Without a rarity, a blacklist-only profile keeps every non-blacklisted sigil and a whitelist
limits keeps to matching sigils. With a non-empty `rarity`, a listed rarity or a whitelist match keeps a sigil. Blacklist
matches still discard it, unless `priority: whitelist` lets whitelist matches win. A `[location, affix]` entry matches
only that location with that affix. Sigil rarity is derived from its affixes; with a rarity set, a sigil whose rarity
cannot be derived needs a whitelist match.

```yaml
Sigils:
  rarity: rare
  blacklist: [armor_breakers, resistance_breakers]
  whitelist:
    - vault_of_the_forsaken
    - [iron_hold, shadow_damage]
  priority: whitelist
```

### Tributes

A tribute matches if its name starts with a listed `name` or its rarity appears in `rarity`. You can omit the
`tribute_of_` prefix. Use the names in [tributes.json](assets/lang/enUS/tributes.json), including variant suffixes
such as `_resolute`. An empty filter (`Tributes: {}`) matches nothing. Mythics are always kept.

```yaml
Tributes:
  name: [harmony, ascendance_resolute]
  rarity: [legendary, unique]
```

### GlobalUniques

`GlobalUniques` keeps any unique that matches one of its entries; keys within an entry must all match. To target a
specific unique, use `uniqueAspect` under [Affixes](#affixes). Uniques matching nothing are handled by the Unfiltered
Unique Behavior setting.

| Key                    | Meaning                                                                           |
| ---------------------- | --------------------------------------------------------------------------------- |
| `minPower`             | Minimum item power                                                                |
| `minGreaterAffixCount` | Minimum number of greater affixes                                                 |
| `minPercentOfAspect`   | Minimum aspect roll as a percentage of its range                                  |
| `profileAlias`         | Label shown in logs and vision mode instead of the file name (`<alias>.<unique>`) |

```yaml
GlobalUniques:
  - minPower: 900
  - minGreaterAffixCount: 2
    minPercentOfAspect: 80
    profileAlias: cool_stuff
```

## Paragon overlay

![sample](assets/paragon_overlay.jpg)

Enable **Import Paragon** in the importer to store the build's Paragon boards in the profile. Toggle the overlay with
F10 (Settings > Hotkeys) and follow the on-screen instructions to scale it until the golden outline matches the red
board lines; the position is saved. Use borderless windowed mode if the overlay does not appear.

## Info Panel Overlay

![sample](assets/readme/infopanel_vert.png)
![sample](assets/readme/infopanel_hort.png)

Toggle with F6 (Settings > Hotkeys). It shows World Boss, Legion, and Helltide timers synced from
[helltides.com](https://helltides.com) and session gold and experience rates. Drag to move it; right-click for
options such as locking, layout, size, font, and which stats to track.

Gold and experience are read through TTS. Gold tracking starts when you open the inventory. Experience tracking starts
when you hover the experience bar, or automatically on inventory open if enabled, using the bar position set under
Exp Config > Configure EXP Bar Position:

![sample](assets/readme/infopanel_expbar.png)

## Develop

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [prek](https://prek.j178.dev/), then:

```bash
git clone https://github.com/d4lfteam/d4lf
cd d4lf
uv sync
uv run python -m src.main
```

On macOS/Linux the app starts in GUI-only mode: settings and profiles work, but TTS, window detection, overlays,
hotkeys, and automation are disabled. If installation asks for Visual Studio, install the Build Tools with "MSVC C++"
and "Windows 11 SDK".

See [AGENTS.md](AGENTS.md) for the code layout and conventions, and the
[game data guide](assets/lang/enUS/How%20to%20add%20to%20these%20files.md) for catalog updates.

Before submitting a PR:

```bash
prek run -a
uv run pytest -m "not selenium" -n logical
```

`prek install` runs the checks before every push.

### Use of AI for PRs

AI is allowed, but you are responsible for your PR: test it, understand it, and fix bugs it causes. Keep each PR small
and to one feature, since release notes are generated from PR titles. Follow the Python comment guidance in
[AGENTS.md](AGENTS.md#python). The maintainer does not use AI and must be able to read and maintain the code.

## Credits

- Icon based on [CarbotAnimations](https://www.youtube.com/carbotanimations/about)
- Some of the OCR code is originally from [@gleed](https://github.com/aliig)
- Names and textures for matching from [Blizzard](https://www.blizzard.com)
- Thanks to NekrosStratia for the initial idea and help with TTS mode
