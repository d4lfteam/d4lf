# Tooltip performance on Windows 4K

Measured January 1, 2027 on Diablo IV 3.3.1.74542 with the UTF-16 DLL from `e1291086`. The [live benchmark setup](windows-4k.md) uses a 3840 × 2036 game window and 50 items on stash tab 2.

## Live highlighting

| Measurement                  | Main `e1291086` | Optimized detector |
| ---------------------------- | --------------: | -----------------: |
| Highlights shown             |           49/50 |            100/100 |
| Hover median / P95           |    303 / 445 ms |       288 / 312 ms |
| Clear median / P95           |      54 / 68 ms |         58 / 77 ms |
| D4LF CPU per attempted hover |          410 ms |              42 ms |
| Peak working set             |         662 MiB |            343 MiB |
| Peak private memory          |         793 MiB |            401 MiB |

The benchmark launched the app with its temporary profile, connected to the game, warmed up on three slots and ran `Benchmark.highlight`. Main ran once and the optimized detector ran twice. The CPU totals per pass were 20.516 s on main and 2.047 and 2.141 s with the changes. The app used about 90% less CPU on this workload. The game still has to draw the tooltip and D4LF still confirms it on a second capture. Clear times were slightly higher in this sample.

Main timed out on slot 41. The last observed colors agreed on all 49 shared slots. The stash and inventory checks passed. The live runs preceded the final corner selection adjustment for overlapping templates. That adjustment was checked by replay, so the table is an estimate for the final code.

## Component measurements

Each row compares the median over 50 slots. These measurements cover individual operations, overlap in the detection pipeline and cannot be added together. The memory rows measure peak allocations visible to Python's `tracemalloc` during one call. Native OpenCV scratch space and GPU memory are outside that measurement.

| Operation                                               |  Baseline |    Final | Ratio |
| ------------------------------------------------------- | --------: | -------: | ----: |
| Reject an early frame before the tooltip appears        | 22.779 ms | 0.176 ms |  129× |
| Locate the top corner on a settled tooltip              |  4.945 ms | 0.184 ms |   27× |
| Find the header divider, peak traced allocation         | 347,078 B | 16,476 B |   21× |
| Confirm three unchanged markers, peak traced allocation |  57,016 B |  1,026 B |   56× |

### How the operations were measured

- Park the pointer between slots. Capture each tooltip strip 25 ms after entering the slot and again 450 ms later. Replay the same BGRA arrays with the original and changed functions, using the slot's reported rarity. Exclude capture and file I/O. Use elapsed time from `perf_counter_ns`.
- Compare the original `find_descr_with_diagnostics` with its quick search on the early frame. The first two probes may defer an exhaustive search. On settled frames the complete detector took 20.13 ms versus 1.19 ms at the median, including the bottom edge.
- Compare `_find_top_left` with `find_header_corner` given the detected divider. Measure the divider separately by tracing the original header search including its full-area fallback and the new sampled line search with full-resolution verification. Time each original image operation once per slot, the quick probe ten times and the other new operations five times. Average repetitions within each slot.
- For `confirmation_crop`, use the same markers and a separate equal copy of the frame. Start and stop tracing for each call. Checking the maximum absolute difference avoids the temporary boolean arrays.

All 50 settled tooltips were found. The final crop matched main exactly on 48 slots. On slots 11 and 21 a magic corner scored 0.94 where main selected a common corner scoring 0.80 or 0.81. The crop starts 5 pixels farther right and 3 pixels lower, with the same bottom edge. The archived replay cases retained their expected crops, dividers and affix marker positions.
