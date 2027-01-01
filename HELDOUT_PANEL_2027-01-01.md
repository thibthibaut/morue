# One-shot sealed-heldout panel — pre-registered 2027-01-01

Status: **PRE-REGISTERED BEFORE ANY SEALED-HELDOUT RESULT FOR THESE CANDIDATES**.

## Why

Full dev has been used for gene/variant selection in E6-b and E7. Amendment A6 makes sealed heldout primary for tuned weights; the same selection-risk applies to the E7 gene choice. This panel fixes the candidate set and decision rules before measurement. It is a confirmation panel, not a new tuning set.

## Fixed candidates and hashes

| label | commit | source |
|---|---|---|
| main-reference | `4546630650250e623580f37bdec180ea28e5d9f0` | `origin/main` |
| e2c-revival | `343f87ebde6788e593223e70b0df5280122b244e` | `origin/e2-c-revival` |
| e6b-v2b | `cae82c18605eefec27dc9ccb5e78183d31670110` | `origin/e6-b` |
| e6b2-pair29 | `ef6efc91d086c74340bffab02767f74f225480f4` | `origin/e6-b2` |
| e7-t2-only | `df106eed935491bcf228f34ca52c57816257827a` | ancestor of `origin/e7` |
| e7-combo | `71b313754bc4ce521f82a354843a5450a76e93e2` | `origin/e7` |

No other branch, gene, or variant is admitted to this panel. In particular E7b, E6-b3, and E6-c are excluded. E6-c currently has a master-review allocation blocker; an allocation-only rewrite must prove eval-score identity before reusing any result, while any eval-changing rewrite requires a fresh holdout.

## Measurement

- Data: pookie `~/data/sample_heldout.tsv` (11,694 positions), accessed only by the master agent's panel script.
- Before scoring, compare FEN keys between `sample_dev.tsv` and `sample_heldout.tsv` and abort unless the overlap count is exactly zero; record only the count, never the overlapping rows.
- Command per fixed binary: `~/venv/bin/python ~/static_mae_precise.py --engine <binary> --tsv ~/data/sample_heldout.tsv --jobs 4`.
- The precise scorer is the canonical `static_mae.py` computation with only output precision changed (six decimals); the master must cross-check main-reference against `hl_measure.py mae --split heldout --worst 0` before admitting candidate results.
- Record aggregate full MAE, all label-magnitude and piece-count buckets, Spearman rho, and sign agreement to six decimal places.
- Archive raw aggregate logs as `~/hl-logs/heldout_panel_<label>.log`; do not emit per-position labels or worst-position lists.
- Build each exact hash in a separate `~/ws/heldout-panel-<label>` worktree. Record binary hash and source commit alongside the result.

## Decision rules (fixed now)

1. Apply each experiment's existing pre-registered target and guards; this panel does not relax them.
2. Universal guards: no bucket may regress by more than +2%; E7 additionally keeps its stricter rho −0.005 / sign −0.003 bands. A6's PST_SCALE Spearman warning remains operative for E6-b.
3. E2-c and E7 candidates must show a consistent improvement under their existing H1/E7 keep rules, not merely a flat result. E6-b must satisfy A6 on sealed heldout and still requires fixed-depth plus winrate strength evidence. E6-b2 may advance only as the PAIR-only fallback with no PST_SCALE change and no guard breach.
4. Passing this panel makes a candidate eligible for the already-required strength gate; it does **not** automatically merge it.
5. Failing a target or guard means REJECT/PARK for that exact hash. No gene shopping on this holdout.

## One-shot rule

After these aggregate results are revealed, no new variant may be evaluated on this same sealed holdout. Any eval-changing follow-up is a new experiment and requires a freshly sampled, pre-registered holdout from previously unused lichess data before implementation/tuning. Allocation-only or documentation changes may reuse a result only after byte-identical eval output is demonstrated on the full dev set and a fixed position sample.

## Independent fast evidence already fixed before this panel

- Master full-dev static: E7 combo 137.8 (all buckets improved); E6-b2 138.5 (near-neutral); reference 138.6.
- Master fixed-depth E6-b A/B had reference as A. Book: reference 52.5/100, candidate 47.5/100. Endgame: reference 53.5/104, candidate 50.5/104 (48.557692%). Combined: reference 106/204, candidate 98/204 (48.039216%). Small n and not significant, but directionally negative; this is why E6-b cannot merge on MAE alone.
