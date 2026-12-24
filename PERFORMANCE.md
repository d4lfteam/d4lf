# Runtime comparison

Measured on Apple Silicon, macOS, Python 3.15.3. Each value is the median wall time per workload across seven timed batches after warmup. Both runs used the same uv environment and fixtures. The baseline is `6b587b68`. The benchmark excludes startup, disk image loading, live capture and drawing. Rows overlap and should not be added together.

## Runtime workloads

| Workload                                                          |    Before |    After | Time saved | Main change                                                                                 |
| ----------------------------------------------------------------- | --------: | -------: | ---------: | ------------------------------------------------------------------------------------------- |
| Cancel after a missed tooltip, including 5 ms before cancellation | 153.53 ms |  6.36 ms |        96% | Wake the retrying worker on cancellation                                                    |
| 100 consecutive TTS menu groups                                   |  8.225 ms | 0.097 ms |        99% | Discard completed non-item groups and stop rescanning them                                  |
| Four affix rows found by the first template                       |  5.864 ms | 0.758 ms |        87% | Limit queued work and stop when the expected rows are present                               |
| Affix search with no rows                                         |  5.560 ms | 4.084 ms |        27% | Share the grayscale crop and reuse workers                                                  |
| 1080p inventory, 13 occupied slots                                |  4.582 ms | 2.176 ms |        52% | Check independent junk candidates concurrently                                              |
| 1080p inventory, 31 occupied slots                                |  5.140 ms | 2.414 ms |        53% | Same inventory changes on a fuller grid                                                     |
| All 58 captured TTS items                                         |  1.989 ms | 1.170 ms |        41% | Combined parser changes below                                                               |
| Four grayscale separator templates                                | 11.139 ms | 8.218 ms |        26% | Convert the search area once per group                                                      |
| Twelve color corner templates                                     |  3.514 ms | 2.951 ms |        16% | Pack strided pixels once, reuse workers and skip masked-score cleanup on unmasked templates |
| Inventory open check                                              |    195 µs |   124 µs |        36% | Reuse workers for repeated searches                                                         |
| First match on a 5 × 5 tiled stash fixture                        |  3.352 ms | 2.065 ms |        38% | Return after the first peak, including for tooltip bottom edges                             |

The cancellation harness substitutes a missing tooltip and a ready overlay. The menu workload repeats the four-line filter control fixture. The early bullet case places the first real marker template at four positions on a synthetic background. The remaining vision inputs use repository screenshots or template fixtures with simulated capture strides. The corner and separator benchmarks search fixed areas on an inventory screenshot. They measure search costs independently of tooltip detection success.

## Component measurements

| Operation                                                            |   Before |    After | Time saved |
| -------------------------------------------------------------------- | -------: | -------: | ---------: |
| Find item starts in 58 TTS blocks, checking uppercase before regex   | 759.4 µs |  69.5 µs |        91% |
| Resolve all canonical item types via index                           | 179.2 µs |   2.5 µs |        99% |
| Check material suffixes on 58 metadata lines using precomputed names |  44.5 µs |  10.9 µs |        75% |
| Resolve rarity on 58 metadata lines via lookup                       |  37.8 µs |   6.1 µs |        84% |
| Read 133 affixes directly from regex groups                          | 433.1 µs | 346.6 µs |        20% |
| Check armor and weapon membership using frozen sets                  |   9.4 µs |   6.0 µs |        36% |
| Classify 33 synthetic bright slots using OpenCV means                | 224.1 µs | 154.5 µs |        31% |
| Run three parallel stash templates on the shared pool                | 323.9 µs | 209.7 µs |        35% |

The shared pool keeps up to 12 threads available. Parallel slot checks can increase instantaneous CPU usage. The parser retains small lookup tables. Absolute times and the benefits of concurrency will vary on Windows. No live game latency, total CPU or memory savings are inferred from these measurements.

## Reproduce

Run from the changed worktree in a POSIX shell. The archive supplies the baseline modules and data to the same benchmark script.

```sh
baseline=$(mktemp -d)
git archive 6b587b68 src tests assets pyproject.toml | tar -x -C "$baseline"
PYTHONPATH="$baseline" uv run python tests/integration/benchmark.py
PYTHONPATH=. uv run python tests/integration/benchmark.py
```

The harness checks all expected parser outputs, inventory counts, the first peak against exhaustive matching, and the synthetic bullet count. A separate comparison across all eight UI screenshots found identical slot lists, menu detection results and selected corner and separator searches.
