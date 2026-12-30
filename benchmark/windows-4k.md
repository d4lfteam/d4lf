# D4LF performance on Windows 11 | 2026-12-26

The original measurements below used the performance changes through `080cf0d` based on `origin/main` at `93fa9c0`, with the updated replay harness and Diablo IV running. AMD Ryzen 9 9950X3D (16 logical processors visible), NVIDIA GeForce RTX 5090, 63.6 GiB usable RAM, 3840 × 2160 desktop, Windows 11 Pro build 26300, CPython 3.15.2 via uv.

Times are wall-clock milliseconds unless labeled as CPU time. P95 uses the nearest rank. Built-in live and replay measurements discard one warm-up round per workload.

## Reproduce the benchmarks

Run these from the worktree with the benchmark changes. The first two commands work without the game or a network connection. The second needs a desktop session. The third measures read-only captures with Diablo IV running.

```powershell
uv run --offline python -m src.tools.benchmark --rounds 30 --samples replay.json
uv run --offline python -m src.tools.benchmark --ui --rounds 30 --samples ui.json
uv run python -m src.tools.benchmark --live --rounds 100 --samples live.json
```

Each row measures one operation. Some operations overlap, so adding their medians would double count work. The live hover and item actions below were separate experiments. None of the commands above sends game input.

## Live capture and highlighting on the open stash

Compared the MSS worker from `c8778f2` with DXGI Desktop Duplication on the same machine. Diablo IV was in the foreground in borderless fullscreen on the primary 4K display. Both workers detected tab 0 and 48 occupied slots on every timed check. The first seven rows use two 50-sample batches per worker, in MSS, DXGI, DXGI, MSS order. The last row comes from a separate experiment with the previous and updated highlighting code.

| Operation                                      | Trials per build | Before median ms | After median ms | Speedup | Before P95 ms | After P95 ms |
| ---------------------------------------------- | ---------------: | ---------------: | --------------: | ------: | ------------: | -----------: |
| Full frame                                     |              100 |          34.5286 |          4.2467 |    8.1× |       37.5606 |       9.5109 |
| Tooltip strip                                  |              100 |          12.0363 |          3.6834 |    3.3× |       15.2499 |       8.6145 |
| Inventory grid                                 |              100 |           6.1530 |          3.6661 |    1.7× |        9.2766 |       9.1210 |
| Sort icon                                      |              100 |           4.5505 |          3.1882 |    1.4× |        7.0669 |       8.3433 |
| Stash open                                     |              100 |           5.2638 |          4.1277 |    1.3× |        7.9130 |       8.9662 |
| Tab index                                      |              100 |           5.3800 |          4.8208 |    1.1× |        8.2003 |       9.2384 |
| Fresh stash capture and classification         |              100 |          12.9170 |          9.1393 |    1.4× |       15.6589 |      12.9035 |
| Pointer exit through Tk clearing the highlight |               20 |         175.3980 |          7.3554 |   23.8× |      275.8566 |       9.8994 |

Full-frame process CPU time fell from 17.03 to 0.63 ms per request, about 27× less. Windows accounts for CPU in coarse increments, so the ratio is approximate. Full-frame median wall time improved 8.1× here and 12.4× in an earlier 100-sample run. The 23.8× improvement in clearing an existing highlight measures pointer movement through Tk processing the clear. These gains do not extend to the whole scan, initial tooltip appearance, marking or transfers.

### Small-region tail latency

Despite faster medians, P95 increased by 1.28 ms for the sort icon, 1.05 ms for the stash header and 1.04 ms for the tab check. In a separate 120-read icon probe, P95 was 8.32 ms, with a 7.94 ms P95 waiting for the GPU and 0.34 ms updating the desktop. These percentiles are measured independently. Direct readback without the GPU snapshot still had an 8.02 ms P95. Raising GPU priority to +7 gave 7.82 ms in one run. The application keeps normal priority. Blocking on Map directly increased full-frame CPU time from 1.22 to 5.21 ms compared with waiting on a completion event in a separate 90-read experiment.

### Startup, memory and display coverage

The backend prepares one Direct3D device per adapter during the existing startup delay. One unprepared first read took 143 ms. After preparation, the first icon took 10.6 ms and five reads after idle took 5.2–14.1 ms. These are individual observations. The worker releases duplication, cached pixels and unused textures after two seconds without requests. A process that captured an icon, checked the stash and requested a full frame in six cycles with 2.15 s pauses went from 120 MiB resident before device creation to 147 MiB prepared and 183 MiB after the first cycle. It stayed near 183 MiB. These measurements exclude GPU memory, utilization and energy.

On each fresh request DXGI checks for a new presentation. The worker retains a GPU snapshot to serve different regions between presentations. Only the requested region is mapped for NumPy. Existing views keep their pixels until released. An unavailable or invalid session triggers one attempt to recreate it. Persistent failures reach the caller. There is no MSS fallback.

Twelve full-client and cropped capture pairs matched known pixels in bordered and borderless test windows on both 4K displays and across their boundary. A packaged probe also captured both displays and a spanning region. Automated tests cover negative offsets, rotations, display changes and retained views. The fullscreen measurements used the primary display. Exclusive fullscreen and displays driven by different physical GPUs remain unverified. Capture uses visible desktop pixels, so covering the game can change results.

For known grid slots, highlighting checks pointer position every 6 ms while a highlight is displayed. A 150 ms image check still handles changes under a stationary pointer and locations outside those grids. Leaving a slot clears the highlight without waiting for a screen read or searching for a missing tooltip.

### Windowed Diablo IV across two 4K displays

Windows reported 168 DPI on the primary display (175% scaling) and 144 DPI on the secondary (150%). The game started with a 3816 × 2012 client area at (12, 52). Ten placements included 1920 × 1080 and 2560 × 1440 on both displays, 3440 × 1440 on the primary, 2237 × 1231 on the secondary, and three 2560 × 1440 windows with the display boundary through the center, stash or inventory.

After each move, park the pointer in the middle of the client area and allow the UI to settle. In 120 checks (12 per placement after warm-up), full and cropped reads agreed on the stash header, open inventory, 48 occupied slots and markings. The active tab was 0 throughout. With the original brightness check, six favorite slots were consistent, but 18 pairs also reported extra favorites on slots 8, 26 or 29. Agreement between capture paths does not verify the favorite detector. All ten moves to the first occupied slot landed on its center and produced a tooltip. In a separate pass, six Tk outlines matched the expected screen coordinates and dimensions, including one across the seam. That pass supplied an item to the TTS handler and used real tooltip pixels.

Nine scripted moves and resizes measured from immediately before SetWindowPos until the camera reported the new Windows client bounds. Median time fell from 968.2 ms with one-second polling to 18.3 ms with window location notifications. The sequence often began just after a poll, so the baseline overstates typical random waits. This measures coordinate updates. Two consecutive successful stash checks sometimes took about 750 ms after resizing. A tooltip covering the stash header also prevented detection until the pointer moved away. The test restored the window and pointer without clicking or sending keys.

### Favorite detection

Bright animated item borders sometimes exceeded the old brightness threshold. At 1920 × 1200 the bookmark itself fell below that threshold. The updated classifier checks the pale center, blue right edge and blue tip. Hovering can hide the left edge.

On the same 48-item stash, compare both rules on each fresh grid after the window settles. The six visible bookmarks were at slots 36, 37, 39, 40, 41 and 43 (one-based). The final run covered 48 frames at each of 14 client sizes from 1280 × 720 to 3816 × 2012. The old rule returned the wrong set on 151 of 672 frames. The updated rule returned the expected set on all 672. Separate hover checks on the six marked slots and seven bright unmarked slots were correct on all 78 reads. No items or markings changed. These checks require visible pixels. During resizing some frames were black, and at 1366 × 768 the separate stash header check failed even with a readable grid.

In 100 paired replays of a captured 3816 × 2012 client's stash grid, alternating the order of the two classifiers after ten warm-ups, median classification time went from 3.12 to 3.31 ms. This excludes capture. The regression fixtures in `tests/assets/ui/stash_flags_*p.png` contain marked and unmarked corners side by side, with hovered examples below.

### Reproducing the comparison

Use the updated `src/tools/benchmark.py` for both builds. Bring Diablo IV to the foreground within ten seconds and keep it there. The live command captures a frame, waits 350 ms, warms each region once and checks focus before each timed capture. Delays vary from 12 to 28 ms outside the timer to avoid repeatedly sampling one refresh phase. Fresh requests may see the same presentation. The first four capture rows end when the caller receives a BGRA array. The `*_cpu_mean` values use process CPU for the batch divided by the number of captures, including foreground checks and loop overhead.

For the table, run 50 rounds per batch, pool each worker's two batches before computing percentiles and apply the same pacing to three additional operations. Time `Stash.is_open()`, `Stash.active_tab()` and `stash.classify(capture(force_new=True, region=stash.grid.bounds()))` separately. Validate the returned state outside the timer. The comparison used the same camera code with each worker in turn and checked the foreground window and client bounds before each trial.

For the separate clearing experiment, hover the first occupied stash slot for 275 ms. Detect the real tooltip on a fresh strip and construct `_TooltipPresence`. Draw an outline with `HighlightingVisionMode` and start `check_for_item_still_selected` after Tk completes the draw. For trial i from 0 through 20, wait `25 + (47 * i) % 140` ms and use `Mouse.move_direct` to move to the game window center. Time from just before the move until Tk finishes drawing `ClearCommand`. Verify that both tooltip markers have changed after leaving. Discard trial 0, restore the pointer and report only complete runs. Earlier attempts interrupted by cursor movement, lost focus or a timeout were excluded. The experiment sent no clicks or keys and did not measure physical display scanout.

In a separate 100-pair check using the original brightness check, both backends agreed on occupancy and markings on every pair. Both sometimes reported extra favorites at slots 9–11 (one-based) with a stationary pointer. Six favorites were consistent. Agreement between backends does not establish that the classification was correct.

## Historical live game measurements

Diablo IV was in the foreground throughout the capture run. The first stash tab was open. All 100 stash checks detected the chest, tab index 0 and 48 occupied slots. The stash grid measured 1224 × 972 pixels. This capture pass sent no input.

The previous unpaced live benchmark measured the first five rows. A separate loop timed Stash.is_open, Stash.active_tab and Stash.classify on a fresh capture of the stash bounds, including capture time in the last row.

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

The 71 tooltip fixtures each run 30 times. The detect and markers rows run the full searches. The tooltip_unchanged row checks the entire tooltip strip against the previous detection. The inventory_open rows verify the last matched icon pixels after warm-up. Both checks and tooltip confirmation use independent copies with identical pixels. Timing excludes copying, screen capture and the initial search for the cached match. Inventory classification uses a 4K fixture. The import row measures a batch of closest affix matches using every tenth catalog label with every fourth input altered. The 2160p stash fixtures are upscaled from 1080p. Remaining stash rows scan 1080p grids with 28, 28, zero and 50 occupied slots respectively. Inventory marking checks cover two 1080p screenshots with different junk and favorite counts.

| Operation                | Samples | Median ms |  P95 ms |
| ------------------------ | ------: | --------: | ------: |
| detect                   |    2130 |    4.1341 | 20.7551 |
| tooltip_unchanged        |    2130 |    0.2283 |  0.5650 |
| confirm                  |    2130 |    0.0436 |  0.0797 |
| histogram                |    2130 |    0.3041 |  0.5405 |
| markers                  |    2130 |    3.0630 | 13.1767 |
| inventory                |      30 |    5.1366 |  5.6066 |
| import                   |      30 |    0.0130 |  0.0194 |
| stash_tab_2160p          |      30 |    0.1087 |  0.1663 |
| stash_grid_2160p         |      30 |    5.2954 |  5.8944 |
| stash_partial            |      30 |    2.7984 |  3.7727 |
| stash_unchanged          |      30 |    0.0198 |  0.0362 |
| stash_emptied            |      30 |    4.1695 |  5.1706 |
| stash_capacity           |      30 |    1.0751 |  1.4957 |
| inventory_open_1920x1080 |      30 |    0.0195 |  0.0257 |
| inventory_open_2560x1440 |      30 |    0.0067 |  0.0191 |
| inventory_open_5120x1440 |      30 |    0.0107 |  0.0249 |
| inventory_open_3440x1440 |      30 |    0.0088 |  0.0193 |
| inventory_open_3840x2160 |      30 |    0.0146 |  0.0278 |
| inventory_markings       |      60 |    2.5186 |  7.4075 |

## Offline planner, profile and item processing

The d2core case imports a saved planner response with local catalogs and saves YAML in a temporary directory. Four other planners extract one board each. D4Builds parses a seal tooltip. These workloads have different scopes and cannot rank planner performance.

Gold uses three verification messages per round. Experience uses one update. Both use in-memory settings. Transfer verification checks eight removals from 28 source slots against destination capacity. The profile round trip uses the checked-in benchmark YAML in a temporary directory.

Each round processes 58 captured TTS items. Cleanup normalizes lines and checks the item start. Parsing and rule evaluation are timed separately by category. Fast feedback pools all decisions, including those with no display text. It uses one style snapshot per round and excludes loading that snapshot. The fast_feedback_batch row formats all 58 decisions and includes loading the style once. With fixed rules, tts_paired_cold starts with an empty cache and looks up each cleaned message twice in succession (116 lookups). The tts_repeat row then looks up all 58 messages once with the cache populated. These timings exclude TTS transport and drawing.

Paragon rotates all 441 nodes by a quarter turn and builds the grid. The planner cases use sparse node lookups.

| Operation            | Samples | Median ms | P95 ms |
| -------------------- | ------: | --------: | -----: |
| d2core_import        |      30 |    0.5673 | 0.7618 |
| maxroll_board        |      30 |    0.0150 | 0.0189 |
| d4guides_board       |      30 |    0.0076 | 0.0103 |
| mobalytics_board     |      30 |    0.0093 | 0.0118 |
| infinitybuilds_board |      30 |    0.0083 | 0.0107 |
| d4builds_seal        |      30 |    0.1325 | 0.1709 |
| gold                 |      90 |    0.0032 | 0.0066 |
| experience           |      30 |    0.0044 | 0.0063 |
| transfer_verify      |      30 |    0.0060 | 0.0084 |
| profile_load         |      30 |    0.7921 | 1.1250 |
| profile_save         |      30 |    0.5299 | 0.6826 |
| tts_cleanup          |    1740 |    0.0073 | 0.0134 |
| parse_charms         |     360 |    0.0435 | 0.0724 |
| filter_charms        |     360 |    0.0024 | 0.0045 |
| fast_feedback        |    1740 |    0.0002 | 0.0025 |
| fast_feedback_batch  |      30 |    0.0799 | 0.1204 |
| tts_paired_cold      |      30 |    2.2890 | 3.1044 |
| tts_repeat           |      30 |    0.0084 | 0.0127 |
| parse_equipment      |     840 |    0.0481 | 0.0797 |
| filter_equipment     |     840 |    0.0056 | 0.0175 |
| parse_seals          |     180 |    0.0466 | 0.0732 |
| filter_seals         |     180 |    0.0082 | 0.0147 |
| parse_sigils         |      90 |    0.0135 | 0.0246 |
| filter_sigils        |      90 |    0.0035 | 0.0097 |
| parse_special        |     150 |    0.0060 | 0.0087 |
| filter_special       |     150 |    0.0007 | 0.0010 |
| parse_tributes       |     120 |    0.0046 | 0.0074 |
| filter_tributes      |     120 |    0.0027 | 0.0043 |
| paragon              |      30 |    0.0024 | 0.0039 |

## Offline desktop overlays and editor

Withdrawn Tk windows exercise event countdown labels, an identical two-line Fast Vision command that renews the existing textbox timer, a Paragon grid with 63 allocated nodes and a highlighted match with one affix marker. Event timers use local fallback schedules, simulated focus and in-memory preferences. The Paragon draw row measures a full redraw. The paragon_nudge row moves the grid one pixel and saves its position in memory.

The affixes_open row loads 24 groups in a hidden Qt editor and processes pending events. The affix_edit row enters each successive prefix of one affix name through the editable combo box. The desktop measurements exclude visible painting and display latency.

| Operation      | Samples | Median ms | P95 ms |
| -------------- | ------: | --------: | -----: |
| event_timers   |      30 |    0.1171 | 0.1832 |
| fast_draw      |      30 |    0.0166 | 0.0219 |
| paragon_draw   |      30 |    0.2577 | 0.4187 |
| paragon_nudge  |      30 |    0.0034 | 0.0061 |
| highlight_draw |      30 |    0.8617 | 1.1714 |
| affixes_open   |      30 |    4.1359 | 4.4523 |
| affix_edit     |      30 |    0.0600 | 0.0768 |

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
- **TTS and filtering.** Import `tts_items` and `start_connection` from `src.perception`. Call `tts_items.subscribe(callback)` before `start_connection()` and `tts_items.unsubscribe(callback)` after the run. Load the benchmark YAML with `ProfileDocumentStore` and build the evaluator from `src/tools/replay/features.py`. Park for 250 ms, discard stale messages, then time from `Mouse.move_direct` to the slot center through the callback, `parse_item_text`, `should_keep` and `fast_feedback`. Timestamp each stage. Allow 750 ms for a message. Compare the title with the visible tooltip and log mismatches, duplicates, parser returns of `None` and exceptions separately. Recheck Melted Heart of Selig and Ring of Starless Skies. Keep curved mouse travel in a separate series.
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
| Remote event schedule         | Open the info panel with F6 by default. Instrument `EventSchedule.fetch` in `src/overlay/schedule.py` around the HTTP request and around the whole method. Time the first correct panel update separately. Let normal refreshes supply samples.                                                                                                                                                    | Compare upcoming boss, Legion and Helltide times with the returned schedule in UTC. Distinguish fallback timers and failures from successful syncs.                       |
| Live gold and XP              | Enable capture in the info panel. Record baseline totals and a known gain. Time the first relevant TTS message through the updated label. Record verification message counts.                                                                                                                                                                                                                      | Compare deltas against the game. Exclude unrelated gains and restore the capture settings.                                                                                |
| Paragon display               | Load a profile containing boards, open the game board and toggle F10 by default. Measure toggle to aligned grid, board selection to correct nodes, and zoom or drag to settled grid separately.                                                                                                                                                                                                    | Check rotation, allocated nodes and border alignment at the recorded scale. Restore the original board and overlay settings.                                              |

Record any unavailable game state, authorization, service outage or missing fixture alongside the affected workload. Leave it unmeasured until the prerequisite is available.
