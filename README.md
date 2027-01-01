# ![D4LF](assets/logo.png)

D4LF is a Windows loot filter for Diablo IV. Hover over an item to see how it matches your build, or let D4LF
mark favorites and junk in your inventory and stash. Import a build from a planner or make your own filters
in the profile editor.

[Download](https://github.com/d4lfteam/d4lf/releases/latest) · [Setup](#setup) · [Hotkeys](#hotkeys) ·
[Profiles](#profiles) · [Troubleshooting](#troubleshooting) · [Discord](https://discord.gg/YyzaPhAN6T) ·
[Report a bug](https://github.com/d4lfteam/d4lf/issues) · [Ko-fi](https://ko-fi.com/d4lfteam)

![D4LF in Diablo IV](assets/thumbnail.jpg)

## What you can filter

- [Equipment](#affixes) by type, rarity, item power, affix rolls and [greater affixes](#greater-affixes)
- [Uniques](#globaluniques) by aspect roll and [legendary aspects](#aspectupgrades) by Codex upgrade
- [Seals and charms](#seals-and-charms) by affixes, rarity or unique aspect, plus charm sets
- [Sigils](#sigils) by location, affix or rarity and [tributes](#tributes) by name or rarity

<a name="how-to-setup"></a>

## Setup

D4LF reads English item text through Diablo IV's screen reader and uses screenshots to locate items.
Supported aspect ratios range from 16:10 to 21:9.

### Install D4LF

Upgrading? If TTS stays disconnected, close Diablo IV and rerun `install_dll.cmd` from the new release.

1. Download the D4LF ZIP from the [latest release](https://github.com/d4lfteam/d4lf/releases/latest) and extract it.
1. Find the folder containing `Diablo IV.exe`. In Battle.net, click the gear next to **Play** and select
   **Show in Explorer**. In Steam, right-click Diablo IV and select **Manage > Browse local files**.
1. Run `install_dll.cmd` from the extracted folder. Approve the administrator prompt, enter the game folder path
   and follow the certificate prompts.
1. Launch `d4lf.exe`. Once configured, you can also run without the GUI using `d4lf-consoleonly.bat`.

The installer copies `saapi64.dll` into the game folder and signs it with a local certificate. It adds the
certificate to your Windows user's Trusted Root store and downloads SignTool if needed. The DLL sends screen
reader text to D4LF, so you won't hear the screen reader voice.

### Game settings

In Diablo IV, set the language to **English** and check these options.

- **Gameplay > Gameplay** — enable **Advanced Tooltip Information**. Without it, D4LF can misread items
  without warning.
- **Accessibility** — enable both **Use Screen Reader** and **3rd Party Screen Reader**.
- **Graphics** — set **Font Scale** to **Small** or **Medium** and turn off **HDR**.

### Try your first profile

1. In **Profile Importer**, paste a build URL from Maxroll, Mobalytics, D4Builds, D4Guides, InfinityBuilds or
   d2core and import it. You can also create a profile in **Profile Editor**.
1. In **Settings > Profiles**, check the profiles you want to use. A match in **any** active profile keeps
   the item. The tooltip highlights show matches for the top profile.
1. Open your inventory and hover over a few items. Vision mode starts automatically. Press **F9** to toggle it.
   For a controller, select `fast` under **Settings > UI & Theme > Vision Mode Type** and restart D4LF.
1. Review **Settings > Loot Behavior** before pressing **F11**. By default, D4LF favorites matches and marks
   unwanted items as junk. It skips existing favorites and junk. **Press F11 again to stop.**

For hover previews only, enable **Settings > Automation > Vision Mode Only**. This disables automatic
filtering and transfers.

**Browser requirements** — InfinityBuilds always needs Google Chrome. D4Guides needs Chrome when **Import Seals**
or **Import Charms** is enabled. These requirements apply regardless of the **Browser** setting.

## Hotkeys

Change these defaults in **Settings > Hotkeys**. Press the same filter or transfer key again to stop a run.

| Key                | Action                                                                                                  |
| ------------------ | ------------------------------------------------------------------------------------------------------- |
| **F6**             | Toggle the [info panel](#info-panel)                                                                    |
| **F7**             | Move selected item types from stash to inventory                                                        |
| **F8**             | Move selected item types from inventory to stash                                                        |
| **F9**             | Toggle hover previews                                                                                   |
| **F10**            | Toggle the [Paragon overlay](#paragon-overlay)                                                          |
| **F11**            | Filter items, preserving existing junk and favorite marks                                               |
| **Shift+F11**      | Clear junk and favorite marks, then filter again                                                        |
| **Ctrl+Shift+F11** | Clear junk and favorite marks without filtering                                                         |
| **Ctrl+F11**       | **Drop** unwanted items from inventory when the stash is closed. With the stash open, mark junk instead |
| **F12**            | Exit D4LF                                                                                               |

With the stash open, D4LF filters the selected tabs before your inventory. In **Settings > Stash & Transfer**,
set **Max Stash Tabs** to 6 or 7 to match your game, unlock all available tabs and choose **Stash Tabs to Filter**
(the first two by default). Check **Move to Inventory Types** and **Move to Stash Types** before using F7 or F8.
Both default to all item types.

## Vision mode

Hover anywhere on a vendor offer to see the same preview as an inventory item.

Choose a mode in **Settings > UI & Theme > Vision Mode Type** and restart D4LF. To move the `fast` overlay,
set **Advanced > Fast Vision Mode Coordinates**.

| `highlight_matches` highlights matching affixes on the tooltip       | `fast` shows the result immediately and supports controllers |
| -------------------------------------------------------------------- | ------------------------------------------------------------ |
| ![Highlighted affixes](assets/readme/settings-highlight_matches.jpg) | ![Fast preview](assets/readme/settings-fast.jpg)             |

## Troubleshooting

- **“TTS connection has not been made yet.”** Check both [screen reader settings](#game-settings) and confirm
  that `saapi64.dll` is next to `Diablo IV.exe`. If the DLL is missing, rerun `install_dll.cmd` with that folder.
- **Settings fail to load or D4LF crashes on startup.** Close D4LF, open `%USERPROFILE%\.d4lf` in File Explorer
  and rename `params.ini` to `params.ini.bak`. Restart D4LF and reselect your profiles. This resets settings
  while preserving your profile files.
- **Filtering or transfers don't start.** Check that **Settings > Automation > Vision Mode Only** is off.
  If Diablo IV runs as administrator, run D4LF with the same permissions.

## Paragon overlay

![Paragon board alignment](assets/paragon_overlay.jpg)

Enable **Import Paragon** in the importer to store the build's Paragon boards in the profile. Toggle the overlay with
F10 (Settings > Hotkeys) and follow the on-screen instructions to scale it until the golden outline matches the red
board lines; the position is saved. Use borderless windowed mode if the overlay does not appear.

## Info panel

![Vertical info panel](assets/readme/infopanel_vert.png)
![Horizontal info panel](assets/readme/infopanel_hort.png)

Toggle with F6 (Settings > Hotkeys). It shows World Boss, Legion, and Helltide timers calculated from their fixed
in-game schedules, including the second Helltide in Nahantu/Skovos, and session gold and experience rates. Drag to move
it; right-click for options such as locking, layout, size, font, and which stats to track.

Gold and experience are read through TTS. Gold tracking starts when you open the inventory. Experience tracking starts
when you hover the experience bar, or automatically on inventory open if enabled, using the bar position set under
Exp Config > Configure EXP Bar Position:

![Experience bar configuration](assets/readme/infopanel_expbar.png)

## Profiles

Imported profiles are saved as YAML files in `%USERPROFILE%\.d4lf\profiles`. Paste that path into File Explorer
to back up or share a profile. Use **Profile Editor** to edit it visually or use the YAML examples below.
D4LF validates profiles on startup.

Under **Settings > Loot Behavior**, you can disable filtering for equipment, sigils, tributes, seals or charms.
D4LF skips every item in a disabled category, including Mythics. In enabled categories, D4LF always keeps Mythics.
It also keeps all sigils or tributes if no active profile filters that category. Review **Unfiltered Unique Behavior**
and **Aspect Upgrade Handling** if D4LF keeps items that don't match your filters.

Use the exact names from the catalog. For example, use `chest armor` for the item type and
`maximum_life` for the affix. Valid names are in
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

Dropped items have at most four greater affixes; only crafting adds a fifth. If a build marks five, "Require all GAs" in
the importer sets `minGreaterAffixCount: 4`, so any four of the five must be greater.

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

## Development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), [prek](https://prek.j178.dev/) and a C compiler.
On Windows, install Visual Studio Build Tools with MSVC C++ and the Windows 11 SDK. The first sync compiles
the pixel routines in `native/`. Downloaded releases include the compiled module.

```bash
git clone https://github.com/d4lfteam/d4lf
cd d4lf
uv sync --locked
uv run python -m src.main
```

On macOS/Linux the app starts in GUI-only mode: settings and profiles work, but TTS, window detection, overlays,
hotkeys, and automation are disabled.

See [AGENTS.md](AGENTS.md) for the code layout and conventions, and the
[game data guide](assets/lang/enUS/How%20to%20add%20to%20these%20files.md) for catalog updates.

Run the [project checks](AGENTS.md#checks) before submitting a PR. Install the pre-push hooks with `prek install`.

### Use of AI for PRs

AI is allowed, but you are responsible for your PR: test it, understand it, and fix bugs it causes. Keep each PR small
and to one feature, since release notes are generated from PR titles. Follow the Python comment guidance in
[AGENTS.md](AGENTS.md#python). The maintainer does not use AI and must be able to read and maintain the code.

## Credits

- Icon based on [CarbotAnimations](https://www.youtube.com/carbotanimations/about)
- Some of the OCR code is originally from [@gleed](https://github.com/aliig)
- Names and textures for matching from [Blizzard](https://www.blizzard.com)
- Thanks to NekrosStratia for the initial idea and help with TTS mode
