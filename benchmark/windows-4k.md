# D4LF performance on Windows 11 | 2026-12-26

Measured on the performance changes through `080cf0d` based on `origin/main` at `93fa9c0`, with the updated replay harness and Diablo IV running. AMD Ryzen 9 9950X3D (16 logical processors visible), NVIDIA GeForce RTX 5090, 63.6 GiB usable RAM, 3840 × 2160 desktop, Windows 11 Pro build 26300, CPython 3.15.2 via uv.

Times are wall-clock milliseconds. P95 uses the nearest rank. Built-in live and replay measurements discard one warm-up round per workload.

## Reproduce the benchmarks

Run these from the worktree with the benchmark changes. The first two commands work without the game or a network connection. The second needs a desktop session. The third measures read-only captures with Diablo IV running.

```powershell
uv run --offline python -m src.tools.benchmark --rounds 30 --samples replay.json
uv run --offline python -m src.tools.benchmark --ui --rounds 30 --samples ui.json
uv run python -m src.tools.benchmark --live --rounds 100 --samples live.json
```

Each row measures one operation. Some operations overlap, so adding their medians would double count work. The live hover and item actions below were separate experiments. None of the commands above sends game input.

## Live game

Diablo IV was in the foreground throughout the capture run. The first stash tab was open. All 100 stash checks detected the chest, tab index 0 and 48 occupied slots. The stash grid measured 1224 × 972 pixels. This capture pass sent no input.

Run `uv run python -m src.tools.benchmark --live --rounds 100` for the first five rows. A separate loop timed Stash.is_open, Stash.active_tab and Stash.classify on a fresh capture of the stash bounds, including capture time in the last row.

| Operation                              | Samples | Median ms |  P95 ms |
| -------------------------------------- | ------: | --------: | ------: |
| foreground                             |     100 |    0.0178 |  0.0298 |
| full                                   |     100 |   41.7955 | 46.7119 |
| strip                                  |     100 |   15.2721 | 18.2428 |
| grid                                   |     100 |    6.5671 |  8.2529 |
| icon                                   |     100 |    3.9378 |  5.5107 |
| Stash open                             |     100 |    5.2889 |  6.5256 |
| Tab index                              |     100 |    7.0072 |  8.3321 |
| Fresh stash capture and classification |     100 |   12.6503 | 14.2654 |

The grid row measures inventory capture alone. The strip covers a tooltip and the icon is the inventory sort control.

## Stash scanning and diagnostics

These scan and diagnostic results are retained from the previous benchmark. On an earlier 28-item layout, three full scans with marking and clicks intercepted took 1.292, 1.294 and 1.514 seconds. The median was 6.7× faster than the same read-only workload on `1ad4702`. Both versions requested eight junk and fifteen favorite actions per pass. The new scanner confirms a second hover before marking. Four slots did not parse. The live capture table above used a different layout.

Returning from a diagnostic screenshot including fresh capture took 34.2 ms across ten paired trials (median). PNG encoding and file writing completed in the background.

## Live tooltip detection

The tooltip, single-hover TTS and item action measurements below are retained from `f899d0c`. They measure separate operations from the confirmed stash scan.

All 28 occupied slots produced a crop within the 800 ms polling budget. One pass without warm-up timed Stash.hover_item through the first nonempty detection on fresh tooltip strips. Between slots the pointer returned to its starting position for 220 ms outside the timer. This includes mouse travel and polling. Crop identity, stability and overlay paint were not verified.

| Operation                            | Samples | Median ms |   P95 ms |
| ------------------------------------ | ------: | --------: | -------: |
| Hover through first detected tooltip |      28 |  270.5277 | 384.9998 |

## Live accessibility text and filtering

A second pass moved the pointer directly from a neutral location to each slot. Timing began before pointer movement. The listener published 28 item messages. Parsing returned 24 items, which were evaluated using the benchmark profile. The second row includes parsing, filtering and Fast Vision feedback calculation, including calls that produced no display text. It excludes Tk drawing.

| Operation                          | Samples | Median ms | P95 ms |
| ---------------------------------- | ------: | --------: | -----: |
| Hover to TTS item                  |      28 |    6.8909 | 7.9478 |
| Hover through feedback calculation |      24 |    7.3516 | 8.1319 |

The four messages that returned no parsed item were two each for Melted Heart of Selig and Ring of Starless Skies. The cause is unconfirmed. An earlier pass using curved mouse travel produced only eight parsed first messages in 28 attempts. Crossing other slots can trigger intermediate messages, so those measurements are excluded. Neither pass verified item identity against pixels.

## Live item actions

One unmarked item moved from stash slot 28 to inventory slot 33 and back. Both grids returned to their original occupancy and marking states. Slot numbers start at one. Each action ran once.

| Action                  | Elapsed ms |
| ----------------------- | ---------: |
| Withdraw                |     185.11 |
| Mark junk               |     168.68 |
| Change junk to favorite |     167.03 |
| Clear favorite          |     166.56 |
| Return to stash         |     174.91 |

Transfers measure Transfer.send through stable grid verification. Marking measures a Space keypress, parking the pointer, a fixed 120 ms wait and a fresh inventory scan. These timings include deliberate delays and cannot establish the earliest game response.

## Offline image processing

The 71 tooltip fixtures each run 30 times. The detect and markers rows run the full searches. The inventory_open rows use the same image after warm-up and verify the last matched icon pixels. They exclude screen capture and the initial template search. Confirmation reuses the same frame. Inventory classification uses a 4K fixture. The import row measures a batch of closest affix matches using every tenth catalog label with every fourth input altered. The 2160p stash fixtures are upscaled from 1080p. Remaining stash rows scan 1080p grids with 28, 28, zero and 50 occupied slots respectively. Inventory marking checks cover two 1080p screenshots with different junk and favorite counts.

| Operation                | Samples | Median ms |  P95 ms |
| ------------------------ | ------: | --------: | ------: |
| detect                   |    2130 |    4.3748 | 21.2930 |
| confirm                  |    2130 |    0.0427 |  0.0769 |
| histogram                |    2130 |    0.3392 |  0.6207 |
| markers                  |    2130 |    3.3560 | 15.9652 |
| inventory                |      30 |    4.9406 |  5.3122 |
| import                   |      30 |    0.0129 |  0.0185 |
| stash_tab_2160p          |      30 |    0.1018 |  0.1393 |
| stash_grid_2160p         |      30 |    4.9661 |  5.4109 |
| stash_partial            |      30 |    2.4941 |  2.8665 |
| stash_unchanged          |      30 |    0.0178 |  0.0252 |
| stash_emptied            |      30 |    3.7180 |  4.0576 |
| stash_capacity           |      30 |    1.0276 |  1.2812 |
| inventory_open_1920x1080 |      30 |    0.0022 |  0.0051 |
| inventory_open_2560x1440 |      30 |    0.0022 |  0.0039 |
| inventory_open_5120x1440 |      30 |    0.0022 |  0.0039 |
| inventory_open_3440x1440 |      30 |    0.0021 |  0.0034 |
| inventory_open_3840x2160 |      30 |    0.0022 |  0.0231 |
| inventory_markings       |      60 |    1.9369 |  3.0070 |

## Offline planner, profile and item processing

The d2core case imports a saved planner response with local catalogs and saves YAML in a temporary directory. Four other planners extract one board each. D4Builds parses a seal tooltip. These workloads have different scopes and cannot rank planner performance.

Gold uses three verification messages per round. Experience uses one update. Both use in-memory settings. Transfer verification checks eight removals from 28 source slots against destination capacity. The profile round trip uses the checked-in benchmark YAML in a temporary directory.

Each round processes 58 captured TTS items. Cleanup normalizes lines and checks the item start. Parsing and rule evaluation are timed separately by category. Fast feedback pools all decisions, including those with no display text. It uses one style snapshot per round and excludes loading that snapshot. Paragon rotates all 441 nodes by a quarter turn and builds the grid. The planner cases use sparse node lookups.

| Operation            | Samples | Median ms | P95 ms |
| -------------------- | ------: | --------: | -----: |
| d2core_import        |      30 |    0.5637 | 0.6879 |
| maxroll_board        |      30 |    0.0141 | 0.0184 |
| d4guides_board       |      30 |    0.0072 | 0.0095 |
| mobalytics_board     |      30 |    0.0087 | 0.0131 |
| infinitybuilds_board |      30 |    0.0082 | 0.0103 |
| d4builds_seal        |      30 |    0.1242 | 0.1598 |
| gold                 |      90 |    0.0030 | 0.0067 |
| experience           |      30 |    0.0043 | 0.0061 |
| transfer_verify      |      30 |    0.0059 | 0.0088 |
| profile_load         |      30 |    0.7440 | 0.9074 |
| profile_save         |      30 |    0.5377 | 0.6502 |
| tts_cleanup          |    1740 |    0.0072 | 0.0136 |
| parse_charms         |     360 |    0.0456 | 0.0725 |
| filter_charms        |     360 |    0.0025 | 0.0047 |
| fast_feedback        |    1740 |    0.0002 | 0.0023 |
| parse_equipment      |     840 |    0.0478 | 0.0770 |
| filter_equipment     |     840 |    0.0051 | 0.0149 |
| parse_seals          |     180 |    0.0461 | 0.0724 |
| filter_seals         |     180 |    0.0082 | 0.0150 |
| parse_sigils         |      90 |    0.0138 | 0.0290 |
| filter_sigils        |      90 |    0.0036 | 0.0092 |
| parse_special        |     150 |    0.0061 | 0.0103 |
| filter_special       |     150 |    0.0007 | 0.0012 |
| parse_tributes       |     120 |    0.0048 | 0.0079 |
| filter_tributes      |     120 |    0.0028 | 0.0051 |
| paragon              |      30 |    0.0025 | 0.0048 |

## Offline desktop overlays

Withdrawn Tk windows exercise event countdown labels, an identical two-line Fast Vision command that renews the existing textbox timer, a Paragon grid with 63 allocated nodes and a highlighted match with one affix marker. Event timers use local fallback schedules, simulated focus and in-memory preferences. The Paragon draw row measures a full redraw. These measurements exclude physical display latency.

| Operation      | Samples | Median ms | P95 ms |
| -------------- | ------: | --------: | -----: |
| event_timers   |      30 |    0.0983 | 0.1761 |
| fast_draw      |      30 |    0.0169 | 0.0298 |
| paragon_draw   |      30 |    0.2553 | 0.3320 |
| highlight_draw |      30 |    0.9560 | 1.1667 |

## Repeated operations and editor responsiveness

Run these comparisons from the repository root. Each command writes paired samples under `.venv`. The comparison column measures the same inputs with the optimization bypassed. The two rightmost columns measure the optimized path in milliseconds. The editor uses 15 timed pairs, so its P95 is omitted.

```powershell
uv run --offline python -m benchmark.tenfold.editor
uv run --offline python -m benchmark.tenfold.offline
uv run --offline python -m benchmark.tenfold.tk
```

| Operation                                                        | Samples | Comparison median ms | Median ms | P95 ms |
| ---------------------------------------------------------------- | ------: | -------------------: | --------: | -----: |
| Open Affixes with 24 groups                                      |      15 |              42.3941 |    4.7314 |      — |
| Enter an affix name through Qt signals                           |      31 |               0.3922 |    0.0450 | 0.0755 |
| Format feedback for 58 decisions including style setup           |      31 |               1.0915 |    0.0677 | 0.1401 |
| Evaluate 58 repeated TTS messages with a warm cache              |      31 |               2.7032 |    0.0097 | 0.0124 |
| Evaluate two messages per item starting with an empty cache      |      31 |               4.6517 |    2.4734 | 3.1867 |
| Check the inventory icon on a separate identical 4K frame        |      31 |               0.9138 |    0.0110 | 0.0301 |
| Compare an unchanged strip versus detecting the crop and markers |     284 |               7.8614 |    0.2200 | 0.3569 |
| Refresh countdowns and read back four labels                     |      31 |               0.7176 |    0.1374 | 0.2670 |
| Move the Paragon grid one pixel                                  |      31 |               0.2269 |    0.0021 | 0.0063 |

The Affixes tab builds the selected group immediately. Opening the tab created 119 child widgets versus 1,453 with all groups built. Across 24 affix controls, the shared model held 887 rows versus 21,288 separate rows. These counts exclude the cost of opening additional groups later.

The TTS cases start with cleaned messages and a fixed rules snapshot. They exclude profile change checks, transport and drawing. The warm run repeats all 58 messages. The cold run evaluates each twice in succession. The tooltip comparison checks identical pixels for four pairs per fixture with a fixed anchor, item and match. The live worker still needs a second capture and stable tooltip. These measurements do not predict total hover latency.

The timer comparison forces a preference reload on every tick on one side and reuses unchanged preferences on the other. Startup and 240 simulated updates made 241 full settings reads versus one. Paragon movement uses in-memory persistence and excludes the settings popup refresh.

## Coverage limits

The benchmarks cover selected operations. Live planner authentication, browser navigation, remote schedule downloads, full profile editor interactions, a complete scan with real marking enabled and time to visible pixels remain unmeasured. The local non-Selenium suite after the changes passed 1,384 tests with one skip.

## Supporting measurements from the original revision

The guide and application call measurements below predate the new benchmark cases. They are historical and include the old eager Sigils tab load.

### Maxroll guide imports

The 10 URL-based Maxroll import tests had a median of 961 ms and ranged from 852 to 2565 ms. These parallel test bodies include saving to temporary profiles. Network time was not isolated.

### Application calls during tests

A separate serial non-Selenium run used sys.setprofile and perf_counter_ns from function entry to return on the test thread during test bodies. These inclusive timings include profiler overhead, mocked dependencies and error paths. Nested rows overlap. P95 is omitted below 20 samples. The single Paragon conversion is illustrative only.

| Operation                                 | Samples | Median ms | P95 ms |
| ----------------------------------------- | ------: | --------: | -----: |
| automation/loot_mover.py moved            |     233 |    0.0026 | 0.0055 |
| importing/d2core/catalog.py load          |      61 |    0.0008 | 0.0155 |
| importing/pipeline.py save_build          |      54 |    0.2014 | 4.0787 |
| profiles/document.py save_new             |      15 |    2.8071 |      — |
| profiles/document.py load                 |      30 |    0.7335 | 6.3565 |
| perception/parser/item.py parse_item_text |      69 |    0.1985 | 0.4677 |
| item/filter/evaluator.py should_keep      |     149 |    0.0209 | 0.1560 |
| item/filter/engine.py should_keep         |      24 |    0.0378 | 2.4832 |
| loot/fast.py fast_feedback                |       5 |    0.1015 |      — |
| loot/fast.py draw                         |       3 |    0.1289 |      — |
| loot/highlighting/overlay.py draw         |       7 |    3.3798 |      — |
| overlay/statistics.py on_info_stat        |      13 |    0.0289 |      — |
| paragon/transform.py nodes_to_grid        |       1 |    0.0049 |      — |
| profiles/editor/tabs.py load              |      14 |    0.9926 |      — |
| profiles/editor/rule_list.py load         |       8 |    0.2966 |      — |
| profiles/document.py save_existing        |       4 |    1.2347 |      — |
| profiles/session.py load                  |       7 |    0.9452 |      — |
| profiles/sigil/tab.py load                |       7 |   14.7221 |      — |
| settings/loader.py load                   |      14 |    0.9698 |      — |

## Feature coverage and test workload

`uv run pytest -m "not selenium" -n logical --junitxml=result.xml -o junit_duration_report=call` ran with 16 workers in 11.99 seconds. 1,384 passed and one skipped. The table sums passed test body durations by directory from millisecond-resolution JUnit output. Concurrent tests overlap and short calls round to zero. Use these totals to compare suite costs only.

| Area                     | Passed | Sum of test times (ms) |
| ------------------------ | -----: | ---------------------: |
| app                      |     24 |                     25 |
| automation               |     47 |                    685 |
| automation/window        |     11 |                      6 |
| desktop                  |     29 |                    235 |
| game_data                |     18 |                     23 |
| hooks                    |     22 |                     62 |
| importing                |     72 |                     36 |
| importing/d2core         |     89 |                     28 |
| importing/d4builds       |     30 |                     10 |
| importing/d4guides       |     24 |                     18 |
| importing/gui            |     16 |                     45 |
| importing/infinitybuilds |     32 |                     34 |
| importing/maxroll        |     50 |                   9895 |
| importing/mobalytics     |     32 |                     15 |
| integration              |      5 |                    125 |
| item                     |      5 |                      0 |
| item/data                |      4 |                      2 |
| item/filter              |    121 |                     71 |
| loot                     |     28 |                   1232 |
| loot/highlighting        |     30 |                    976 |
| overlay                  |     15 |                    357 |
| overlay/widget           |     16 |                      5 |
| paragon                  |     26 |                      2 |
| paragon/overlay          |     15 |                      2 |
| perception               |     27 |                    124 |
| perception/backend       |      4 |                      2 |
| perception/capture       |      5 |                    100 |
| perception/matching      |     24 |                    267 |
| perception/parser        |     14 |                     25 |
| perception/tooltip       |     28 |                    169 |
| profiles                 |    252 |                   1907 |
| root                     |     22 |                     23 |
| settings                 |    116 |                   2132 |
| tools                    |    131 |                   7078 |

## Manual benchmark runbook

Use these procedures for the gaps above and to repeat the one-off live measurements. The benchmark CLI does not perform these steps.

### Prepare and record a run

1. Record the commit, local changes, date, CPU, GPU, RAM, OS, Python version, game build, window mode, resolution, refresh rate, FPS cap, UI scale, active profile, automation options and configured hotkeys. Keep those fixed across comparisons.
1. Start D4LF with `uv run python -m src.main` from the worktree. Follow the [game setup](../README.md#game-settings). Check the TTS connection with a known item. Use one listener at a time. Close the app before running a standalone listener probe.
1. For internal timings use temporary instrumentation with `perf_counter_ns()` at the boundaries below. Divide differences by 1,000,000 for milliseconds. For visible timings record the input and display together with a high-speed camera. Count frames from input to the first correct displayed frame and multiply by 1,000 divided by recording FPS. Record FPS and the one-frame uncertainty. A screen recording measures captured frames only.
1. For repeatable actions discard one warm-up and aim for 30 measured trials. For state changes and network requests use as many safe, permitted trials as practical. Record individual values, errors, timeouts and successful trials separately. Report sample count, median and nearest-rank P95 for at least 20 samples. Keep cold starts separate. Never count a missing result as zero.
1. Save one row per attempt with run ID, operation, input identifier, elapsed milliseconds, expected result, observed result and status. Keep account data, credentials and private planner URLs out of published results.

### Stash, inventory and TTS

- **Read-only scan.** Open the first tab, park the pointer outside both grids and verify the game is foreground. Record the tab and occupied, favorite and junk slot indices. Create `stash = Stash()`. For 100 rounds after warm-up, time `stash.is_open()`, `stash.active_tab()` and `stash.classify(capture(force_new=True, region=stash.grid.bounds()))` separately. Check all counts against the starting layout.
- **Tooltip detection.** For each occupied slot park outside the grid for 220 ms. Start timing before `stash.hover_item(slot)`. Repeatedly capture the fresh `tooltip_region(slot.center)` and call `find_descr_with_diagnostics` with the slot center and region left offset. Stop at the first nonempty crop or 800 ms. Log misses and verify the crop belongs to that slot. Restore the pointer afterward.
- **TTS and filtering.** Subscribe to `Publisher().subscribe_item` and start the listener with `start_connection()` from `src/perception/listener.py`. Load the benchmark YAML with `ProfileDocumentStore` and build the evaluator from `src/tools/replay/features.py`. Park for 250 ms, discard stale messages, then time from `Mouse.move_direct` to the slot center through the callback, `parse_item_text`, `should_keep` and `fast_feedback`. Timestamp each stage. Allow 750 ms for a message. Compare the title with the visible tooltip and log mismatches, duplicates, parser returns of `None` and exceptions separately. Recheck Melted Heart of Selig and Ring of Starless Skies. Keep curved mouse travel in a separate series.
- **Visible Vision latency.** Run the app with a known matching item and a known nonmatch. Select Fast Vision and then highlighting in separate runs. Enable Vision with F9 by default. Record pointer entry to the correct feedback, and pointer exit to clearing. Check marker alignment and stale text. Use a known match for time-to-first-visible measurements.

### Actions that change items

Obtain permission for the specific run. Use a dedicated test tab and disposable gear. Save before screenshots of both grids and settings. Disable Vision Mode Only for automation, restrict scanning to the test tab and clear unrelated items from inventory. Check focus and tab before each action. Stop on an unexpected change. Never sell, salvage or drop items during these tests.

1. **Single transfer.** Use the last occupied slot in a contiguous tab and leave inventory space. Record the source item and first free destination slot. Time `Transfer.send` from entry through stable verification for withdrawal and deposit separately. Check that only the intended item moved. Verify its identity, position and marks after returning it.
1. **Marking.** Hover an unmarked inventory test item. Time each Space press through pointer parking, a 120 ms wait and fresh inventory classification. Check junk, favorite and unmarked in order. Report the fixed wait. For visible response use the camera method separately.
1. **Full automatic filter.** Prepare a manifest of expected matches, rejects and premarked items. Record the selected tabs, inventory count and loot settings. With the stash open, time F11 by default through completion of the final inventory pass. Repeat with inventory alone. Report total time, evaluated items per second, skipped items and incorrect marks. Check premarked items stayed unchanged. Reset the original marks before every repeat.
1. **Batch transfers.** Select a known subset by mark in settings. Use the configured transfer hotkeys in each direction. Time input through stable source and destination grids. Compare item identities, counts and marks. Record retries and partial transfers. Restore all items, marks, settings and pointer position, then compare with the before screenshots.

### Editor, planners and overlays

| Workload                      | Procedure and timing boundaries                                                                                                                                                                                                                                                                                                                                                                    | Verify                                                                                                                                                                    |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Profile editor                | Work on a copy of `tests/assets/benchmark/profile.yaml`. Measure profile selection to editable controls, adding an affix to its visible row, Save to completed write, then reopen to restored controls. Repeat with a large imported profile and record rule counts.                                                                                                                               | Reload with `ProfileDocumentStore.load` and compare the edited values and untouched rules. Delete only disposable copies.                                                 |
| Planner navigation and import | Use a stable authorized build for each of Maxroll, Mobalytics, D4Builds, D4Guides, InfinityBuilds and d2core. Record build revision, variant, browser version, cache state and import options. Time submit to selectable variants and selection to saved YAML separately. Run with and without Paragon where supported. Use unique temporary filenames and leave automatic profile activation off. | Check expected variants, equipment, affixes and board counts. Record failures and remote throttling. Keep browser launch and network timings separate where instrumented. |
| Sign-in where required        | Have the account owner complete sign-in in the normal browser. Time submission to authenticated page readiness separately from import. Pause recording for credentials and MFA. Use an already signed-in session for repeat imports.                                                                                                                                                               | Verify the intended build is accessible. Record login prompts and cancellations separately.                                                                               |
| Remote event schedule         | Open the info panel with F6 by default. Instrument `_fetch_schedule` in `src/overlay/widget/timers.py` around the HTTP request and around the whole method. Time the first correct panel update separately. Let normal refreshes supply samples.                                                                                                                                                   | Compare upcoming boss, Legion and Helltide times with the returned schedule in UTC. Distinguish fallback timers and failures from successful syncs.                       |
| Live gold and XP              | Enable capture in the info panel. Record baseline totals and a known gain. Time the first relevant TTS message through the updated label. Record verification message counts.                                                                                                                                                                                                                      | Compare deltas against the game. Exclude unrelated gains and restore the capture settings.                                                                                |
| Paragon display               | Load a profile containing boards, open the game board and toggle F10 by default. Measure toggle to aligned grid, board selection to correct nodes, and zoom or drag to settled grid separately.                                                                                                                                                                                                    | Check rotation, allocated nodes and border alignment at the recorded scale. Restore the original board and overlay settings.                                              |

Record any unavailable game state, authorization, service outage or missing fixture alongside the affected workload. Leave it unmeasured until the prerequisite is available.
