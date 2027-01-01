# E6-LOG — e6-b3: gene-ablation matrix for the E6-b tuned weights

Branch `e6-b3`, worktree `/Users/thibaut/ws/morue-e6b3`, created from current
main (4546630; `src/` verified identical to the E6-b base 4973875 by diff).
Date: 2027-01-01. Purpose: answer, with dev/local-heldout data ONLY (the
sealed heldout is never touched), two questions left open by the E6-b review
(`E6-REVIEW.md` on branch e6-b) and amendment A6:

1. Is **PST_SCALE=50** the harmful / shrinkage component of the tuned weights?
2. Is **e6-b2 (PAIR=29 only)** the cleaner candidate?

Context: the master's fastgate (A=reference, B=e6-b) — exact counts per the
master's protocol update (PR #12): **A=reference 52.5/100 book exits and
53.5/104 endgame; candidate e6-b (V2b) 47.5/100 and 50.5/104 (48.5577%);
combined candidate 98/204 = 48.0392%**. Small n per slice but consistent
Direction: e6-b is below 50% in both slices. The implementer's own A/B
(A=V2b vs reference, depth 6, 20 book-exit FENs, 40 games) scored V2b
**48.8%** — same direction, within noise. This ablation attributes the
effect to components.

**Protocol constraint (master PR #12, binding)**: a one-shot sealed-heldout
panel is pre-registered with fixed hashes (main, e2-c, e6-b `cae82c1`,
e6-b2 `ef6efc9`, E7 T2 `df106ee`, E7 combo `71b3137`). No new e6-b3 variant
may be evaluated on that sealed holdout, and no tuning may follow its
results; any eval-changing follow-up needs a fresh holdout. This ablation
therefore uses dev/local-heldout data ONLY. The reviewer's updated
recommendation: **HOLD / lean REJECT for PST_SCALE=50** (PR #7) and merge
**PR #9 (e6-b2) only after sealed confirmation**.

## Method

- Driver: `tools/run_ablation.py` (this branch). Each variant is built by
  patching the gene constants in `src/eval.rs` via `tools/tune_weights.py
  apply` (copied from branch e6-b), the binary is saved to
  `/tmp/e6b3_bin/<variant>_moruesec`, and static metrics are measured with
  two independent scorers: `tools/tune_weights.py mae` (4-decimal FULL +
  canonical equal/endgame/decisive buckets) and `tools/static_mae.py`
  (MAE + Spearman rho + sign agreement). Full machine-readable matrix:
  `tools/ablation_matrix.tsv`.
- Slices (all derived from `/tmp/sample_dev.tsv`, sha256 `beeb97c7…`; never
  the sealed heldout): DEV = full dev 46,553; HELD = local heldout 2,000
  (seed 43, disjoint from the tuning subsample); SUB = tuning subsample
  3,000 (seed 42).
- Variants ablate the components tuned in the E6-b run (V0 endpoint values):
  **PAIR** = BISHOP_PAIR_BONUS 40→29; **PST** = PST_SCALE 100→50;
  **MAT** = material N/B/R/Q 320/330/500/900 → 274/268/438/838;
  **CAP** = KING_TAPER_CAP 2400→2406 (noise-level movement, included for
  completeness). Rows: base, each component alone, pairwise combinations,
  ALL (= the V0 protocol endpoint). PAIR_PST = V2b (branch e6-b).
- After the loop the base genes are re-applied, rebuilt, and
  `cargo test --release` re-run green (verified: post-ablation suite green),
  so the worktree is left at the behavior-identical refactor.

## Static ablation matrix

DEV = full dev (46,553); HELD = local heldout (2,000); SUB = subsample (3,000).
MAE in cp (4 decimals); rho = Spearman; sign = sign agreement (|label|≥100).
REF = reference binary measured with the same tools in the same session;
base = pure refactor at start genes (must equal REF — it does, exactly).

| variant | DEV full | DEV equal | DEV endgame | DEV decisive | DEV rho | DEV sign | HELD full | HELD decisive | HELD rho | HELD sign | SUB full |
|---|---|---|---|---|---|---|---|---|---|---|---|
| REF | 138.6132 | 107.3045 | 158.4295 | 403.6245 | 0.300 | 0.760 | 141.4225 | 425.1230 | 0.295 | 0.740 | 139.2260 |
| base | 138.6132 | 107.3045 | 158.4295 | 403.6245 | 0.300 | 0.760 | 141.4225 | 425.1230 | 0.295 | 0.740 | 139.2260 |
| PAIR | 138.4578 | 107.0707 | 158.3866 | 403.9533 | 0.298 | 0.759 | 141.1000 | 424.9465 | 0.295 | 0.737 | 139.0750 |
| PST | 135.2930 | 102.3495 | 156.8264 | 409.5341 | 0.293 | 0.752 | 137.9750 | 433.1765 | 0.286 | 0.729 | 136.1403 |
| MAT | 132.6251 | 99.5411 | 147.7946 | 411.7419 | 0.303 | 0.760 | 135.7805 | 433.9198 | 0.304 | 0.746 | 132.7750 |
| CAP | 138.6088 | 107.3005 | 158.4323 | 403.6154 | 0.300 | 0.759 | 141.4165 | 425.1176 | 0.295 | 0.740 | 139.2290 |
| PAIR_PST (V2b) | 135.0403 | 101.9940 | 156.7837 | 409.8787 | 0.293 | 0.752 | 137.5745 | 433.0000 | 0.286 | 0.726 | 135.8087 |
| PAIR_MAT | 132.6252 | 99.4697 | 147.7684 | 412.1724 | 0.302 | 0.757 | 135.5980 | 433.7433 | 0.304 | 0.746 | 132.7527 |
| PST_MAT | 128.9977 | 94.2015 | 145.9278 | 417.8528 | 0.300 | 0.754 | 132.1905 | 441.9626 | 0.298 | 0.735 | 129.1920 |
| ALL (V0) | 128.9088 | 94.0198 | 145.9000 | 418.2755 | 0.298 | 0.755 | 131.9320 | 441.7807 | 0.298 | 0.737 | 129.1027 |

Δ vs REF (DEV): PAIR −0.16 cp / dec +0.33 / rho −0.002; PST −3.32 / dec
+5.91 (+1.46%) / rho −0.007 / sign −0.008; MAT −5.99 / dec +8.12 (**+2.01%**,
over the +2% guard) / rho **+0.003**; CAP −0.004 / dec −0.01 / rho 0.000
(pure noise); PAIR_PST −3.57 / dec +6.25 (+1.55%) / rho −0.007; ALL −9.70 /
dec +14.65 (+3.63%) / rho −0.002. HELD tells the same story (PST dec +1.89%,
rho −0.009, sign −0.011; MAT dec +2.07%, rho +0.009; PAIR dec −0.04%, rho
0.000). Component effects are near-additive (e.g. PAIR_PST dec +6.25 ≈
PAIR +0.33 + PST +5.91; ALL dec +14.65 ≈ sum of components), so the matrix
attributes cleanly.

## Findings (static)

1. **PAIR is the only clean component**: small MAE gain on every slice
   (−0.11% DEV, −0.23% HELD), decisive flat (+0.08% DEV, −0.04% HELD),
   Spearman/sign flat (≤0.002). This matches the reviewer's counterfactual.
2. **PST_SCALE=50 is a shrinkage component and the only ranking-negative
   one**: MAE −2.4% (DEV) but Spearman −0.007 (DEV) / −0.009 (HELD), sign
   −0.008/−0.011, decisive +1.46% (DEV) / +1.89% (HELD), equal bucket
   mechanically improved (107.30→102.35) — the exact shrink-toward-zero
   fingerprint the reviewer quantified for V2b.
3. **MAT (the V0 material values) is the largest MAE mover and breaches the
   decisive guard ALONE** (+2.01% DEV, +2.07% HELD) — but its Spearman/sign
   are neutral-to-positive (+0.003/+0.009 rho). Note MAT is NOT in V2b
   (branch e6-b carries PAIR+PST only); it appears only in the V0 endpoint
   and the combination rows.
4. **CAP is pure noise** (ΔMAE −0.004 cp, rho 0.000) — consistent with the
   E6-b log's noise-level assessment.
5. Effects are near-additive, so V2b's (PAIR+PST) signatures decompose as
   PAIR (clean) + PST (shrinkage): V2b's Spearman drop and decisive
   regression are attributable to PST_SCALE, not to PAIR.

## Fixed-depth A/B (depth 6; fastgate; A = variant, B = reference unless noted)

Book exits: first 20 lines of `/tmp/book_exits.fen` (sha256 40f0dac5…),
colors-reversed pairs (games-per-fen 2 → 40 games), max-plies 250.
Endgame: `tools/endgame_suite.fen` (52 FENs). Fixed depth ⇒ deterministic;
load affects only wall time.

| matchup | suite | score (A's perspective) | n | status |
|---|---|---|---|---|
| V2b (PAIR_PST) vs REF (E6-b session) | book exits | 48.8% | 40 | completed |
| V2b vs e6-b2, PST isolation (E6-b session) | book exits | 48.8% | 40 | completed |
| master fastgate, A=REF vs B=e6-b (PR #12 update) | book exits | REF 52.5/100 → e6-b 47.5/100 | 100 | completed (master) |
| master fastgate, A=REF vs B=e6-b (PR #12 update) | endgame | REF 53.5/104 → e6-b 50.5/104 (48.5577%) | 104 | completed (master) |
| master combined, e6-b vs REF | both | **e6-b 98/204 = 48.0392%** | 204 | completed (master) |
| PST vs REF | book exits | — | 40 | **killed by CPU throttle (load 67), no result** |
| MAT vs REF | book exits | — | 40 | **killed by CPU throttle, no result** |
| PAIR vs REF | book exits | — | 40 | **killed by CPU throttle, no result** |
| PST vs REF | endgame | — | — | not started (throttle) |
| V2b vs REF | endgame | — | — | not started (throttle; master's 50.5/104 covers e6-b) |

All three component A/Bs were SIGTERM'd mid-run by the CPU emergency
throttle (local load 67 on 8 cores); per the throttle instruction no
replacements were started. Variant binaries are preserved in
`/tmp/e6b3_bin/` (`base, PAIR, PST, MAT, CAP, PAIR_PST, PAIR_MAT, PST_MAT,
ALL` + `_moruesec`) for the master's sequential restart (jobs≤2, explicit
per-worktree permission). Pookie was not touched.

## Recommendation

1. **PST_SCALE=50 is confirmed as the shrinkage component present in V2b**
   (branch e6-b / PR #7): alone it reproduces V2b's entire signature —
   Spearman −0.007 (DEV) / −0.009 (HELD), sign −0.008/−0.011, decisive
   +1.46%/+1.89%, equal bucket mechanically improved — while PAIR
   contributes only a small clean MAE gain. Since effects are near-additive,
   V2b's ranking drop and decisive regression are attributable to PST_SCALE,
   not PAIR. This supports the reviewer's updated **HOLD / lean REJECT for
   PST_SCALE=50**.
2. **MAT (the V0 material values) is an even larger MAE-shrinkage component
   that alone breaches the +2% decisive guard** (+2.01% DEV, +2.07% HELD)
   while being Spearman-positive (+0.003/+0.009). MAT is NOT in V2b, but it
   is a warning for any future tuner run on these labels: pre-register
   "material values fixed" or add a shrinkage-robust objective (Spearman /
   Huber) alongside MAE, as the reviewer's process recommendation suggested.
3. **e6-b2 (PAIR=29 only, PR #9) is the cleaner candidate**: the only
   component with no negative signature on any measured metric (MAE slightly
   better on all slices, decisive flat, Spearman/sign flat). This supports
   merging PR #9 only after sealed confirmation, per the reviewer.
4. **No genuinely better variant emerged** from the ablation: no row
   dominates PAIR on the guard metrics (MAT/PST_MAT/ALL breach the decisive
   guard; PST is ranking-negative; CAP is noise). Therefore **no new PR is
   opened** — this log is the published negative ablation record. Additionally,
   per master PR #12 the one-shot sealed panel has fixed hashes that do not
   include any e6-b3 variant, so a new variant could not be sealed-screened
   in this cycle anyway (any eval-changing follow-up needs a fresh holdout).
5. **Strength evidence status**: completed A/Bs all show V2b slightly below
   50% vs reference (master: 98/204 = 48.04% combined; implementer: 48.8%
   book exits, twice). Component-level A/Bs (PST/MAT/PAIR vs REF) were killed
   by the CPU throttle before completing — their binaries are preserved in
   `/tmp/e6b3_bin/` for the master's sequential restart. The static matrix
   already attributes V2b's static signatures to PST_SCALE; the component
   A/Bs are the remaining piece to confirm the strength attribution.

## Reproducibility

- Static matrix: apply branch e6-b's `src/eval.rs` refactor (gene block),
  then run `python3 tools/run_ablation.py` from this branch's root (it
  patches genes via `tools/tune_weights.py`, also committed here, builds,
  and measures with `tools/tune_weights.py mae` + `tools/static_mae.py`).
  Raw output: `tools/ablation_matrix.tsv` (committed). Slices: DEV =
  `/tmp/sample_dev.tsv` (sha256 beeb97c7…), HELD/SUB = branch e6-b
  `tools/tune_heldout_local.tsv` / `tools/tune_subsample.tsv` (sha256s in
  the E6-b log §1.4). Sealed heldout never used.
- A/Bs: `tools/fastgate.sh <variant binary> <reference> 6 <fenfile> <jobs> 2`
  with binaries in `/tmp/e6b3_bin/`; FEN file sha256 40f0dac5… (book exits).
- CPU throttle note: the component A/Bs were killed mid-run by the local
  CPU emergency (load 67/8 cores); all engine processes were verified
  stopped and none restarted. The static matrix completed before the
  throttle and the worktree was left at base genes with
  `cargo test --release` green (verified by the driver before the throttle).
