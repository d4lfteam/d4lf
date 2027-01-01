# Tooltip and filter performance on Windows 4K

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

Main ran one pass and the optimized detector two. Main timed out on slot 41. Colors agreed on the 49 shared slots. These runs preceded the final corner selection and the wider divider search. One pass with the final code showed 50/50 highlights with a hover median / P95 of 289 / 321 ms, 42 ms of CPU per hover and a peak working set of 330 MiB. It also showed all 18 hovers over three backpack items.

## Components

Medians over 50 slots, replaying the same captures taken 25 and 450 ms after entering each slot. The rows overlap and cannot be added together. Memory is the `tracemalloc` peak of one call, which excludes native OpenCV buffers.

| Operation                                                 |  Baseline |    Final | Ratio |
| --------------------------------------------------------- | --------: | -------: | ----: |
| Reject an early frame before the tooltip appears          | 22.779 ms | 0.176 ms |  129× |
| Locate the top corner on a settled tooltip                |  4.945 ms | 0.184 ms |   27× |
| Find the header divider, peak traced allocation           | 347,078 B | 16,476 B |   21× |
| Confirm three unchanged markers, peak traced allocation   |  57,016 B |  1,026 B |   56× |
| Compare the second TTS message with the first parsed item |  4.186 µs | 0.055 µs |   76× |

On settled frames the complete detector took 1.19 ms instead of 20.13 ms at the median.

All 50 settled tooltips were found. On slots 11 and 21 the crop starts 5 pixels farther right and 3 pixels lower than on main because a better matching corner was selected. One of the 50 TTS pairs had different text and needed the second parse.

## Affix and aspect placement

On the same 71 settled tooltip crops, the template matcher from `c4506468` and the row detector received the same header position, affix list and aspect flag. Each crop had one warmup and five timed calls. Times exclude capture, tooltip detection, TTS and rendering.

| Marker placement |  Median |      P95 | Correct tooltips |
| ---------------- | ------: | -------: | ---------------: |
| Templates        | 3.78 ms | 18.03 ms |            68/71 |
| Row detection    | 0.15 ms |  0.28 ms |            71/71 |

The replay now checks 36 aspect positions and includes six visible affixes missing from the original labels. It allows two pixels of variation between icon bounds and template centers. On stash slots 2, 3 and 10 the template matcher selected the aspect in the comparison section.

Run `uv run python -m src.tools.benchmark --rounds 5` for current timings. The live check used 19 stash items and three backpack items in a 3840 × 2036 window. Each produced the expected number of rows when paired with its TTS message. The check requested every affix and any aspect, and retried missed captures.
