# Localized dataset generation uses indexed sequential processing

The affix stage dominated generation time because it parsed every Power JSON file only to map power SNO identifiers to
names.

## Decision

- Use section `29` of `CoreTOC.dat.json` as the power SNO-to-name index, falling back to scanning Power files when it is
  absent.
- Keep stages and per-file processing sequential, with no worker-count controls. Thread pools and overlapping stages were
  slower on the target Windows workstation because the workload is dominated by local file I/O and parsing overhead.
- Print `START`/`FINISH` stage messages with file counts and elapsed time.
- Preserve deterministic output; generated-file hashes are the regression guard.

## Evidence

On 2026-07-23 a full run dropped from about 1.88 s to 0.80 s (affix stage 1.48 s to 0.56 s). With the index, one worker
averaged 0.80 s versus 1.08 s or more with 2 to 16 workers. All output hashes matched.
