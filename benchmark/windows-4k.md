# D4LF end-to-end performance on Windows 11

These results measure what a user waits for. The benchmark starts the real GUI app, presses its hotkeys, moves the pointer over real items in Diablo IV and times what appears on screen. RAM and CPU time belong to the D4LF process alone.

## Live comparison on 2027-01-02

Medians for the same items in one session, with D4LF 11.0.0 from source at `3476e95f` and with the change. The December results below used an older version.

| Interaction                                                                   |   Before |   After | Speedup |
| ----------------------------------------------------------------------------- | -------: | ------: | ------: |
| Leave a matching stash slot for empty space until Fast Vision text disappears | 4,804 ms | 25.2 ms |    191× |
| Press F11 until filtering finishes across two tabs and inventory              |  12.97 s |  5.26 s |   2.46× |

**Fast Vision.** Five baseline and 25 updated exits from five matches in tab 1. The updated P95 was 34.5 ms. The text used to stay until its five-second timeout because the game announces nothing over empty space.

**F11.** We cleared the marks on tabs 1 and 2 before each run. They held 19 and 50 items, and the inventory contained three favorites. The two baseline runs took 12.98 and 12.95 seconds. The three updated runs took 5.26, 5.23 and 5.30 seconds. All five produced the same marks in every stash slot, with 23 favorites, 10 junk and 36 unmarked. We restored the original marks and verified both tabs and inventory. D4LF now proceeds as soon as the game announces the expected mark on the same item. If the announcement is missing, the previous keypress delays still apply.

## December 2026 results

| What the user does                                  | Samples | Median ms | P95 ms |
| --------------------------------------------------- | ------: | --------: | -----: |
| Start D4LF until Vision Mode is ready               |       5 |     1,744 |      — |
| Hover an item until its highlight is visible        |      94 |       296 |    443 |
| Leave an item until its highlight is gone           |      94 |        55 |     72 |
| Hover a match until Fast Vision text is visible     |      23 |        26 |     36 |
| Move to another item until Fast Vision text is gone |      23 |        26 |     34 |
| Filter two stash tabs and the inventory (72 items)  |       3 |    10,914 |      — |
| Move 9 junk items from the stash to the inventory   |       3 |       615 |      — |
| Move 9 junk items from the inventory to the stash   |       3 |       544 |      — |

P95 uses the nearest rank and is omitted below 20 samples. The slowest filter run took 11,314 ms. Each run marked 26 items.

The highlight waits for two matching captures of the tooltip, so its time includes the game's own fade-in. Fast Vision needs only the accessibility text.

## RAM and CPU

| Workload                                      | Peak RAM MiB | Peak private MiB | CPU time                         |
| --------------------------------------------- | -----------: | ---------------: | -------------------------------- |
| Start until Vision Mode is ready              |          300 |              304 | 1.13 s per start                 |
| Highlighting, pointer still for 20 s          |          325 |              392 | 0.28 s, 1.4% of one core         |
| Highlighting, hovering one item after another |          675 |              834 | 0.37 s per item, 39% of one core |
| Fast Vision, pointer still for 20 s           |          303 |              305 | 0.36 s, 1.8% of one core         |
| Fast Vision, hovering one item after another  |          304 |              305 | 0.01 s per item, 3% of one core  |
| Filter two stash tabs and the inventory       |          390 |              486 | 0.58 s per run, 5% of one core   |
| Move 9 junk items from the stash              |          394 |              489 | 0.39 s per move                  |
| Move 9 junk items back to the stash           |          393 |              488 | 0.16 s per move                  |

Peak RAM is the highest working set, sampled every 50 ms. The start row shows the median memory once Vision Mode was ready. CPU time is the median and adds up all threads. Windows counts it in steps of about 16 ms, so short workloads are approximate. The filter and moves ran after highlighting in the same session, which explains their higher memory. GPU use and the processes D4LF starts, such as the signature check at startup, are not included.

## Setup

- AMD Ryzen 9 9950X3D, NVIDIA GeForce RTX 5090, 64 GB RAM, Windows 11 Pro build 26300, 160 Hz.
- Diablo IV 3.3.1.74542 in a maximized window on a 3840 × 2160 desktop. The game area is 3840 × 2036.
- D4LF 10.3.0 from source with CPython 3.15, including the border and pointer fixes this change builds on. The packaged app can start at a different speed.
- Default settings with `tests/assets/benchmark/profile.yaml` as the only profile. Only junk is moved between stash and inventory.
- Stash tab 1 held 19 items and tab 2 held 50, 34 of them boss materials and consumables. The inventory held 3 favorites, which the filter skips.

Three mythic items are left out of the timings. The measured version could not read mythics announced as "Ancestral Mythic Helm" or similar, so they got no highlight and the filter skipped them. [#1106](https://github.com/d4lfteam/d4lf/pull/1106) fixes this. One Fast Vision hover is also left out because its text did not appear within two seconds.

## Run it again

Stand next to the stash, open it and keep at least nine inventory slots free. Carry only favorites, otherwise the benchmark refuses to start. Close D4LF first, since only one instance can receive the game's text. The hover tab should be full so that moved junk returns to the same slots.

```powershell
uv run python -m src.tools.end_to_end --filter-tabs 1 2 --tab 2 --rounds 3 --launches 5 --output e2e.json
```

This takes about four minutes. Leave the mouse, keyboard and window focus alone until it finishes.

The benchmark clears the marks on the filtered tabs so that every run marks the same items. It then restores the original marks and stops with an error if the stash or inventory differs from the start. It never sells, salvages or drops items. Your own D4LF settings stay untouched because the app runs with a temporary home folder.

- **Start** runs from process creation until the log reports Vision Mode.
- **Hover and leave** run from just before the pointer moves until a fresh screen capture shows or no longer shows the overlay color. Captures add a few milliseconds. Every item on the hover tab is measured, in two passes.
- **Filter and moves** run from the hotkey press until the log reports the end. Item counts are checked after each move.
