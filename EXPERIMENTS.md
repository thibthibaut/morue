# Experiment Log — Heuristic Learning for morue

Purpose: rigorous, git-versioned record of every experiment for the
planned paper on Heuristic Learning (HL) for a chess engine. HL =
feedback signals edit the evaluation **code** directly (no neural net,
no gradient descent); inspiration: "Beating Neural Nets with Code"
(trinkle23897.github.io/beating-neural-nets).

Every entry ties to an engine commit. Machine-readable mirror:
`experiments.jsonl` (one JSON object per line, for plots/tables).

## Measurement protocol

- **Fast loop (proxy, dense)**: held-out MAE of the static eval vs
  lichess cloud-eval cp labels, plus worst-error inspection →
  heuristic backlog. Both sides White-perspective centipawns.
- **Slow loop (ground truth, periodic)**: winrate vs Stockfish 19 at
  fixed skill levels, fixed movetime, via tools/match.py.
- **Ship rule**: an eval edit stays only if held-out MAE improves AND
  slow-loop winrate does not regress.
- **Split discipline (paper rigor)**:
  - Tune on **dev** only. Draw the worst-error backlog from dev.
  - **heldout stays sealed** during tuning. Exception already
    committed: E0's backlog was printed from heldout (top-15) —
    disclosed here; impact minimal (inspection only, no edits yet).
  - **Final paper numbers** must come from a FRESH sample drawn with
    a different reservoir seed (full rescan ~35 min on pookie), never
    inspected during tuning. Do this before writing results sections.
- Record negative results — they are publishable (see A1).

## Dataset provenance

- Source: https://database.lichess.org/#evals — `lichess_db_eval.jsonl.zst`
- License: **CC0 1.0** (verified 2026-12-31, database.lichess.org)
- Downloaded to pookie: 2026-12-22; size 22,553,228,074 bytes (21 GiB)
- Full scan 2026-12-31: 418,731,891 rows → 60,948,146 qualified (14.6%)
- Schema (nested): `{"fen": "...4-field...", "evals": [{"pvs":
  [{"cp"|"mate": ..., "line": ...}], "knodes": ..., "depth": ...}]}`
- Hygiene rules (each verified empirically against the raw dump):
  1. label = deepest eval entry with a `cp` key, depth >= 30
  2. exclude `mate`-key labels
  3. exclude |cp| > 2000 — the dump encodes forced mates as
     cp=±20000 AND tablebase/forced wins as large cp (observed:
     15265, 10038, -6004 on lines that deeper entries prove as mate);
     a static eval cannot express them
  4. exclude statically illegal positions (python-chess `is_valid()`:
     fantasy analysis-board FENs, bad castling rights, too many
     pieces/pawns)
  5. residual noise accepted: statically-legal but absurd positions
     (~1-4%, e.g. color-swapped setups with sf=0 labels); sample is
     FIXED so MAE stays comparable across edits; triage manually.
     Material-vs-label mismatch is NOT a junk filter (real tactics
     compensate material, e.g. Kxf7 drawing K+Q vs K).
- Sampling: reservoir over qualified rows, seed 42, 60,000 rows;
  dedup by FEN (0 collisions); split md5(fen)%5==0 → 20% heldout /
  80% dev; 4-field FENs get " 0 1" appended by `--eval` mode.
- Filter-stage counts: heldout 12,052 → 11,694 (dropped 282 mate/TB
  labels, 74 bad castling, 2 piece/pawn-count); dev 47,948 → 46,553
  (dropped 1,026 mate/TB, 360 bad castling, 9 piece/pawn-count).
- Sample file md5 (pookie ~/data/): heldout
  `4ac43785311c7e166230f4298eb4f762`, dev
  `c69bf2733da4ad8d5a10c79da6a4b978`. Raw (uncleaned) backups:
  `sample_heldout_raw.tsv`, `sample_dev_raw.tsv`.
- Pipeline scripts: pookie `~/hl_measure.py` (sample+mae, stdlib),
  `~/clean_sample.py` (run with `~/venv/bin/python`, python-chess
  1.11.2). Not yet committed to the repo (decision pending).

## Environment

- Measurements run on **pookie** (tibo@192.168.1.122): Intel Core
  i7-7820HQ @ 2.90 GHz (4c/8t), 31 GiB RAM, Debian 12 (bookworm),
  x86_64. Engine built with rustup user-level, release profile.
- Stockfish 19 official binary at `~/bin/sf` (no root needed).
- Dev machine: Apple Silicon (arm64), macOS 15.7.7 — used for
  development, code review, local tests; NOT for benchmark numbers.

## Pre-HL ablations (search improvements, Phase 4 → 4.5)

### A1 — TT + killer moves + null-move + draw knowledge (commit c926baa vs fefe13c)
- Date: 2026-12 (Phase 4.5)
- Change: Zobrist keys, transposition table (persists across `go`),
  killer moves, null-move pruning (min depth 3, R=2), draw knowledge
  (repetition, 50-move, insufficient material)
- Result (NEGATIVE for strength, positive for efficiency):
  - Fixed-depth scores **identical** to Phase 4 baseline
  - Fixed-depth A/B: exactly 50% (all games fivefold repetition draws)
  - Movetime A/B: noisy 50–75%, zero losses
  - TT: 45–89% fewer nodes; kiwipete depth 5 user time 1.36s vs 2.43s
- Conclusion: **eval, not search, is the bottleneck** → motivation
  for the HL pivot. Both engines draw each other by fivefold
  constantly → eval conversion problem (KING_TABLE penalizes king
  activity); logged as heuristic backlog item.

## HL experiments

### E0 — Baseline: BasicEval vs lichess cloud-eval labels (commit 7484ecb)
- Date: 2026-12-31
- Type: baseline (no eval change; measurement infrastructure)
- Engine: `moruesec --eval` batch mode, release build on pookie
- **Held-out MAE = 140.3 cp** (n=11,694; median 81, p90 350, max 3325)
- Dev MAE = 139.6 cp (n=46,553; median 80, p90 349) — splits agree
- By piece count (heldout): >=20 pieces 123.1 cp (n=4,117) |
  10–19 pieces 142.8 cp (n=4,632) | **<10 pieces 160.5 cp (n=2,945)
  — endgames weakest → first heuristic target** (king activity,
  passed pawns, tapered PSTs)
- Artifacts: pookie `~/mae_heldout_baseline.log`, `~/mae_dev_baseline.log`
- Notes: MAE has an irreducible floor — labels come from depth-30+
  search (tactics), output is static; metric is a directional proxy.
  Slow-loop strength baseline (winrate vs SF skill levels) NOT yet
  measured — required before E1.

### E0 addendum (2026-12-31) — reference points & metric critique

Computed on the same held-out set (n=11,694), engine outputs
reproduced locally (identical MAE 140.3 → pookie/local consistent):

| metric | BasicEval | material-only | predict-0 |
|---|---|---|---|
| MAE (all) | 140.3 | 133.7 | **71.6** |
| MAE (\|label\|>=100, n=1,926) | **297.5** | 306.9 | 381.6 |
| Pearson r | **0.268** | 0.252 | n/a |
| Spearman rho | **0.293** | 0.277 | n/a |
| sign agreement (\|label\|>=100) | **0.741** | 0.704 | 0.412 |

- Label distribution: 83.5% of labels are |cp|<100 (roughly-equal
  positions — realistic for real games, but dominates plain MAE).
- **Finding: plain MAE on this sample is a weak proxy** — the trivial
  predict-0 baseline beats BasicEval (71.6 vs 140.3) because MAE mostly
  rewards saying "equal". On decisive positions (|label|>=100) the
  ordering flips: BasicEval best (297.5), and PSTs help vs
  material-only on every decisive-position metric.
- Interpretation: on positions where one side is genuinely better we
  are ~3 pawns off on average (297 cp), get the sign right 74% of the
  time, and rank positions weakly in line with SF deep eval
  (rho ~ 0.29). "1.4 pawns off" understates and mislabels the gap.
- Action proposed: add MAE-on-decisive / Spearman / sign-agreement to
  hl_measure.py permanently and to the ship rule; keep sample as-is.

### E<n> — <short title>
- Date:
- Commit: (engine binary measured)
- Hypothesis:
- Change: (files/functions, diff summary)
- Fast loop: heldout MAE x → y (dev: x → y); buckets: ...
- Slow loop: winrate vs SF level L at fixed movetime: x% → y%
- Decision: keep / revert (ship rule applied)
- Artifacts: (log paths)
- Notes: (include negative results)

## Summary table

| ID | Date | Commit | Change | Heldout MAE | Dev MAE | <10 pc MAE | Slow loop | Decision |
|----|------|--------|--------|-------------|---------|-----------|-----------|----------|
| A1 | 2026-12 | c926baa | TT+killers+null-move+draws | n/a | n/a | n/a | fixed-depth 50% A/B | kept (efficiency) |
| E0 | 2026-12-31 | 7484ecb | baseline BasicEval | **140.3** | 139.6 | 160.5 | not measured | baseline |
