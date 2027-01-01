# Anomalies observed in this benchmark run — REV 3 (correction)

Run metadata: see `loss_bench.json` → `metadata` (2027-01-01, depths 4/6/8,
cap 300s, load 82→32 on 8 cores, all rows deterministic, 0 capped).

## REV 3 STATUS: NOT REPRODUCED — downgraded to watch note

**Master reproduction (2027-01-01) did NOT reproduce the depth-8
no-bestmove anomaly.** Same binary, verified by hash:
`morue-main-ref/moruesec` sha256
`ddb9027fc73b8d7ddbd6f164ac690620452fa44687acbedc3456223956e89f1c` —
identical to the `morue_sha256` recorded in this run's `loss_bench.json`
metadata, so the original observation and the reproduction used the same
binary.

Reproduction evidence (artifacts committed under `analysis/bench/repro/`):

| artifact | sha256 | content |
|---|---|---|
| `repro/morue-anomaly-d8-raw.log` | `498dd1c50b67ee6960d43a7773a06d9245f38df96d7fcafc962ddbb33f307c50` | raw UCI `go depth 8` → `info depth 8 score cp -20 nodes 6368503`, `bestmove b3c4` |
| `repro/morue-anomaly-d8-movetime-raw.log` | `498dd1c50b67ee6960d43a7773a06d9245f38df96d7fcafc962ddbb33f307c50` | raw UCI `go depth 8 movetime 300000` → identical output (byte-identical log) |
| `repro/master-rerun-loss_bench.json` | `84b13cc7d6aa3c795d6ab43ad3354f4137f5601bb2acebc56bb53c98d69241d7` | current `tools/loss_bench.py` on the single FEN, run twice: depth 8, `b3c4`, −20cp, 6,368,503 nodes, 19.56s, `morue_error: null`, `morue_deterministic: true`, `capped: false`, stderr empty, `complete: true` |

**Conclusion: the original depth-8 no-bestmove observation is NOT
REPRODUCED and is reclassified as a suspected original harness-or-load
artifact.** The original benchmark run executed at load 82–87 on 8 cores
with ~76 concurrent sibling `moruesec` gate processes; an external kill
during sibling gate cleanup (or another transient under that load) is a
plausible cause of the observed stdout-EOF-without-bestmove. The cause
**cannot be determined retrospectively** because the original driver
preserved neither the process returncode nor stderr (see below).

**The stack-overflow hypothesis is withdrawn as unconfirmed.** Rev 2
listed it as "suspected"; with the master's clean reproduction on the
same binary hash, there is no evidence of an engine defect. **No stack
fix is asserted as needed.** The `thread::spawn` default-stack
observation (`src/uci.rs:195`) remains a legitimate hardening idea but is
not tied to any observed failure.

**This anomaly does NOT block E8 strength screens.** The P0 blocker from
rev 2 is removed; see `BASELINE_E8.md` rev 3. A **watch note** is kept
instead (below).

## Watch note (kept, rev 3)

If a no-bestmove / null-morue row ever recurs in a future
`loss_bench.py` run, treat it as a potential correctness issue and
re-open with evidence: the current driver records `morue_error`,
`morue_stderr_tail`, and `morue_returncode` per row (returncode capture
added in rev 3), so a recurrence will come with diagnosable evidence
instead of a bare stdout EOF. Periodic re-runs of
`tools/loss_bench.py --fens analysis/critical_fens.txt --depths 4,6,8`
under a CPU token are the watch mechanism; owner: analysis agent (this
worktree), triggered by master.

## Driver-version record (why the original cause is undeterminable)

- The original benchmark run (outputs in `loss_bench.csv` /
  `loss_bench.json`, row: FEN
  `3qr1k1/3bppb1/3p2p1/ppr3B1/2nNPQ1P/1B3P2/PPP5/1K1R3R w - - 0 1`,
  depth 8) used a driver that **preserved neither the process
  returncode nor stderr** — stdout EOF was the only signal, so
  "process exited after 14.85s with no output" could not be
  distinguished between engine crash, external kill, or harness
  artifact. Both duplicate runs showed the identical symptom.
- The driver was fixed immediately after that run (same commit as the
  outputs): `morue_error` + `morue_stderr_tail` capture; rev 3 adds
  `morue_returncode`. The committed CSV/JSON are historical artifacts
  of the pre-returncode driver; the master's re-run
  (`repro/master-rerun-loss_bench.json`) was produced by the
  stderr-capturing driver and shows a clean pass.
- Original row record (unchanged, for the historical record): morue
  move/score/nodes null, wall 14.85s, `capped: false`, both duplicates
  identical; depths 4 and 6 on the same FEN completed normally
  (d6: 723,711 nodes, 7.39s, move f4c1); SF19 completed d8 normally
  (h4h5, +22).

## Original rev-1/rev-2 narrative (superseded, kept for history)

Rev 1 documented the observation and suspected a search-thread crash
(stack overflow via `src/uci.rs:195` default 2 MiB stack, or a panic
reported only via stderr at `src/uci.rs:179`). Rev 2 elevated it to a
P0 correctness blocker for E8 strength screens. **Both are superseded
by this rev 3 correction**: the anomaly is not reproduced on the same
binary hash, the blocker is removed, and only the watch note above
stands. No engine source was ever modified by this analysis work.
