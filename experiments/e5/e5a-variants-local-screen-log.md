# E5-a2 / E5-a3 — honest experiment log: local static-MAE dev screen, exact arithmetic, failed targets, and the blockaded-passer distinctness question

- Experiment IDs: E5-a2 (branch `e5-a2`, commit `7c98d11`), E5-a3 (branch
  `e5-a3`, commit `f1eedcf`); reference: main `4546630` (src/ identical to
  the variants' merge-base `7e64c39`, verified by diff); E5-a gene A
  (`e5-a` `273efd6`) screened for comparison.
- Dates: variants implemented 2026-12-31; pookie screen of gene A failed
  2026-12-31; this local screen + analysis 2026-12-31/2026-01-01
  (late session, local Mac only, no ssh/pookie).
- Method: independent `cargo build --release` of each origin branch in
  detached temp worktrees; full clean dev sample `/tmp/sample_dev.tsv`
  (n=46,553; heldout sealed, untouched); `tools/static_mae.py`
  (pure-stdlib scorer over the engine's `--eval` batch mode).
- CPU-throttle note: the exact-arithmetic re-derivation and both
  simulations in §5–§7 were computed OFFLINE from the already-dumped
  per-position scores (`/tmp/e5screen_scores.tsv`) during a local CPU
  emergency — no engine execution, no new screens. All engine runs
  predate the throttle and completed synchronously.
- Decision: **REVERT both variants (do not merge). Recommendation and
  distinctness assessment in §7–§8.**

## 1. Pre-registered targets with exact threshold arithmetic

From BASELINE_E5.md §E5-a (fixed before implementation): endgame-bucket
(<10 pieces) static MAE **−3% or more**; full dev MAE within **+0.5%**;
equal bucket (|label|<100) within **+2%**. Thresholds computed from the
precise measured main values (rounded canonical in parentheses):

| criterion | arithmetic | threshold |
|---|---|---|
| full dev no-regression | 138.6132 × 1.005 | **≤ 139.3063** (138.6 × 1.005 = 139.2930) |
| equal no-regression | 107.3045 × 1.02 | **≤ 109.4506** (107.3 × 1.02 = 109.4460) |
| endgame target | 158.4295 × 0.97 | **≤ 153.6766** (158.4 × 0.97 = 153.6480) |

Verdicts below use the precise-measured thresholds; using the rounded
canonical thresholds changes no verdict (largest difference 0.03cp on
the endgame target, and no measured value sits within 0.03cp of it).

## 2. Screen validation (two exact reproductions)

The local screen reproduced **to the decimal** both the canonical main
panel and E5-a gene A's pookie failure, so local numbers are directly
comparable to the pookie panel:

| engine | full | equal | 100–500 | ≥500 | ≥20pc | 10–19 | <10 | ρ | sign |
|---|---|---|---|---|---|---|---|---|---|
| main local | 138.6 | 107.3 | 216.4 | 515.8 | 122.0 | 140.4 | 158.4 | 0.300 | 0.760 |
| main canonical (pookie) | 138.6 | 107.3 | 216.4 | 515.8 | 122.0 | 140.4 | 158.4 | 0.300 | 0.760 |
| e5-a local | 144.6 | 115.1 | 215.3 | 505.6 | 123.1 | 146.5 | 170.7 | 0.298 | 0.759 |
| e5-a pookie screen | 144.6 | 115.1 | 215.3 | 505.6 | 123.1 | 146.5 | 170.7 | 0.298 | 0.759 |

## 3. Results — precise MAE (3 decimals, n=46,553) and verdict arithmetic

| bucket (n) | main | e5-a | e5-a2 | e5-a3 |
|---|---|---|---|---|
| full (46,553) | 138.613 | 144.550 | 140.081 | 142.029 |
| equal (38,921) | 107.304 | 115.100 | 109.508 | 112.148 |
| 100–500 (5,544) | 216.371 | 215.343 | 215.339 | 214.802 |
| ≥500 (2,088) | 515.758 | 505.557 | 510.143 | 505.800 |
| ≥20pc (16,114) | 122.019 | 123.099 | 122.500 | 122.631 |
| 10–19pc (18,595) | 140.372 | 146.458 | 142.604 | 144.079 |
| <10pc endgame (11,844) | 158.430 | 170.741 | 160.040 | 165.201 |
| Spearman ρ | 0.300 | 0.298 | **0.301** | 0.299 |
| sign (\|label\|≥100) | 0.760 | 0.759 | 0.760 | **0.762** |

Per-criterion verdict arithmetic (Δ vs main; miss = measured − threshold):

| variant | criterion | measured | Δ vs main | threshold | miss | verdict |
|---|---|---|---|---|---|---|
| e5-a2 | full band | 140.081 | +1.468cp (+1.06%) | ≤139.306 | +0.775cp | **FAIL** |
| e5-a2 | equal band | 109.508 | +2.204cp (+2.05%) | ≤109.451 | +0.058cp | **FAIL** (marginal) |
| e5-a2 | endgame target | 160.040 | +1.611cp (+1.02%) | ≤153.677 | +6.364cp | **FAIL** |
| e5-a3 | full band | 142.029 | +3.416cp (+2.46%) | ≤139.306 | +2.723cp | **FAIL** |
| e5-a3 | equal band | 112.148 | +4.843cp (+4.51%) | ≤109.451 | +2.697cp | **FAIL** |
| e5-a3 | endgame target | 165.201 | +6.772cp (+4.27%) | ≤153.677 | +11.524cp | **FAIL** |
| e5-a (reference) | endgame target | 170.741 | +12.311cp (+7.77%) | ≤153.677 | +17.064cp | **FAIL** |

Target-gap framing for the endgame criterion: hitting −3% required an
**improvement** of 158.430 − 153.677 = **4.753cp**; e5-a2 instead added
+1.611cp (total gap 6.364cp), e5-a3 added +6.772cp (gap 11.524cp).
Both variants moved the target bucket in the **wrong direction**.

What honestly improved (recorded, not hidden): the decisive buckets
(100–500: −1.0..−1.6cp; ≥500: −5.6..−10.2cp vs main), e5-a2's ρ 0.301
(batch best) and e5-a3's sign 0.762 (batch best). Under the
pre-registered rule these do not compensate: the rule is MAE-based and
the target bucket regressed. Ordering: main 138.613 < e5-a2 140.081 <
e5-a3 142.029 < e5-a 144.550 — every positive-passer-bonus variant is
net-negative on full dev MAE.

**Fastgate: NOT RUN.** The task gated the fixed-depth fastgate
(candidate as engine A) on the static screen passing; both variants
failed it. The gate remains available on master permission:
`tools/fastgate.sh /tmp/e5screen-bin/a2 /tmp/e5screen-bin/ref <depth>
tools/endgame_suite.fen` (binaries preserved at `/tmp/e5screen-bin/`).

## 4. Regression decomposition (exact arithmetic)

Per-position scores for all four engines were dumped
(`experiments/e5/e5a-local-screen/e5screen_buckets.py`); positions
classified by passer status (E5-a detection definition; blocked = stop
square occupied by any piece). Pipeline sanity: **no_passer buckets
show +0.000 delta for every variant** (the term does not fire there).

Endgame (<10pc) regression decomposition — ΔMAE contribution =
bucket_n × bucket_Δ / 11,844:

| variant | free_only (n=5,905) | has_blocked (n=2,998) | no_passer (n=2,941) | total Δ | blocked share |
|---|---|---|---|---|---|
| e5-a | 5,905×14.770 = 87,217 | 2,998×19.546 = 58,599 | 0 | 145,816/11,844 = **+12.311** ✓ | 58,599/145,816 = **40.2%** |
| e5-a2 | 5,905×0.727 = 4,293 | 2,998×4.931 = 14,783 | 0 | 19,076/11,844 = **+1.611** ✓ | 14,783/19,076 = **77.5%** |
| e5-a3 | 5,905×4.545 = 26,838 | 2,998×17.801 = 53,367 | 0 | 80,206/11,844 = **+6.772** ✓ | 53,367/80,206 = **66.5%** |

(Each total reproduces the measured endgame Δ exactly — the
decomposition is arithmetically closed.) Full-dev blocked share for
e5-a2: 7,493×4.532 = 33,958 of 68,339 total = 49.7%.

Sub-bucket MAE (precise; Δ vs main):

| bucket | n | main | e5-a | e5-a2 | e5-a3 |
|---|---|---|---|---|---|
| no_passer | 24,436 | 117.592 | +0.000 | +0.000 | +0.000 |
| free_only | 14,624 | 163.465 | +11.604 | +2.351 | +4.733 |
| has_blocked | 7,493 | 158.664 | +14.239 | +4.532 | +11.983 |
| endgame & free_only | 5,905 | 164.515 | +14.770 | +0.727 | +4.545 |
| endgame & has_blocked | 2,998 | 150.247 | **+19.546** | +4.931 | **+17.801** |

## 5. Per-passer-color signed bias (the aggregate masks the structure)

Mean signed error (score − label, White perspective) on has_blocked
positions, split by which color owns the blocked passer(s):

| group | n | main bias | e5-a2 bias |
|---|---|---|---|
| white_only (White's passer blocked) | 3,720 | **+10.79** | +26.35 |
| black_only (Black's passer blocked) | 3,352 | **−26.58** | −41.75 |
| both | 421 | −18.94 | −18.90 |
| endgame white_only | 1,476 | +31.92 | +50.93 |
| endgame black_only | 1,355 | −3.57 | −21.87 |

Reading: main **already overvalues the blocked-passer side in both
color groups** (White's blocked passer → White overestimated +10.79;
Black's → White underestimated −26.58, i.e. Black overestimated). The
aggregate White-perspective bias (−7.6cp) had masked this: two
opposite-signed group biases cancel. Every positive-bonus variant
pushes both group biases **further from zero** (+10.79→+26.35;
−26.58→−41.75) — the bonus amplifies the passer side's overvaluation
exactly as scout2's hypothesis predicts, at the bias level.

## 6. Simulation A — e5-a2 with blocked passers' bonus zeroed

(bonus-modifier form of scout2 idea #3; the free/blockaded split taken
to its extreme). `bonus_i = score_e5a2 − score_main` is the exact
per-position passer-term contribution (the only eval difference between
the two binaries). Zeroing it on blocked passers; mixed free+blocked
positions (n=3,820) bounded both ways; classes: no_passer 24,436,
all_free 14,624, all_blocked 3,673, mixed 3,820.

| variant | full | endgame | equal |
|---|---|---|---|
| main | 138.613 | 158.430 | 107.304 |
| e5-a2 actual | 140.081 | 160.040 | 109.508 |
| SIM blocked=0 (low bound) | 139.352 | 158.792 | 108.427 |
| SIM blocked=0 (high bound) | 139.609 | 159.247 | 108.838 |
| thresholds | ≤139.306 | ≤153.677 | ≤109.451 |

Even zeroing blocked passers entirely: endgame only +0.36..+0.82
(near neutral, still 5.1–5.6cp above the −3% target), full dev still
outside the +0.5% band at the high bound (139.609 > 139.306; the low
bound 139.352 misses by 0.046cp). Equal bucket would pass. **The
bonus-modifier form of the blockaded idea cannot reach the target.**

## 7. Simulation B — penalty-only blockaded term on main (the distinct form)

P(c) = main_score − c·(#white blocked passers) + c·(#black blocked
passers), flat c, occupancy-only blockade (scout2's fuller definition
also counts enemy-*controlled* stop squares — not modeled, see caveats).
Sweep (precise):

| c | full | equal | endgame | Δ endgame vs main |
|---|---|---|---|---|
| 0 (main) | 138.613 | 107.304 | 158.430 | — |
| 10 | 138.310 | 106.858 | 157.806 | −0.623 |
| 20 | 138.126 | 106.547 | 157.346 | −1.083 |
| 30 | **138.044** | 106.356 | 157.002 | −1.428 |
| 40 | 138.056 | **106.273** | 156.769 | −1.661 |
| 60 | 138.345 | 106.409 | **156.634** | **−1.796** |
| 80 | 138.937 | 106.891 | 156.892 | −1.538 (turning back) |

Best flat penalty: full −0.569cp at c≈30 (−0.41%); equal −1.031cp at
c≈40 (−0.96%); endgame **−1.796cp at c≈60 (−1.13%)** — vs the −4.753cp
improvement the −3% target requires (38% of it). Bias zero-crossings:
white_only +10.79 → 0 at c≈10–11; black_only −26.58 → 0 at c≈26
(asymmetric optima; a flat c cannot zero both). Optimal magnitudes are
consistent with the published tuned values scout2 cited (rusty-rival
−54/−51; Voraxis EG blockaded table down to −26).

## 8. Is the blockaded-passer idea genuinely distinct?

**As a modifier of a positive passer bonus (scout2's free/blockaded
split): NO.** That form is bounded by Simulation A — even its extreme
(zeroing) fails the target — and it overlaps what was already
screened: e5-a2's king-distance ladder already discounts catchable
passers, and all four positive-bonus variants (H2, E5-a, e5-a2, e5-a3)
are negative results. scout2's own novelty filter lists "passed pawns
in all forms (E1-H2, E5-a)" as covered; idea #3 is only novel in its
penalty-only reading.

**As a penalty-only term on main's eval: YES, mechanistically
distinct** — no screened experiment subtracts for blockaded passers
relative to main (H2/E5-a/a2/a3 all ADD positive bonuses; E2-c
penalized doubled/isolated, a different feature; E5-b scaled
multiplicatively). The sign is justified per-color (§5): main
overvalues the blocked-passer side in both color groups, and a
symmetric penalty moves both biases toward zero (zero-crossings
c≈10–11 and c≈26). **But its simulated ceiling is small**: best flat
c≈30–60 gives endgame −1.4..−1.8cp (−0.9..−1.1%), full −0.41..−0.57cp,
equal −0.9..−1.0cp — real improvements in sign, an order of magnitude
below the −3% endgame target (38% of the required −4.753cp at best).
Under the E5-a pre-registered bar it would FAIL the target while
PASSING all no-regression guards; under the repo's H1-style rule
(no-regression + any consistent improvement) it would be a marginal
KEEP candidate, comparable to E2-c's profile.

Caveats (honest): (1) the simulation models occupancy-only blockade;
scout2's definition also includes enemy-*controlled* stop squares,
which would flag more positions — effect size could grow or turn;
(2) flat-c assumption — per-color optima differ (≈11 vs ≈26cp), so a
rank/color-dependent table (Voraxis-style) might do modestly better,
bounded by the same order of magnitude; (3) static-eval projection
only — search interaction unmeasured; (4) simulations are offline
arithmetic on dumped scores, not engine runs.

## 9. Decision

1. **REVERT e5-a2 and e5-a3 — do not merge.** Both fail all three
   pre-registered criteria (§3); e5-a2 is the less-bad variant but
   still net-negative on full dev MAE and moves the target bucket the
   wrong way.
2. **Close the positive passed-pawn-bonus line.** Four independent
   negative results across every weight class (E1-H2 flat exhaustive;
   E5-a tapered+king+unstoppable; e5-a2 halved; e5-a3 gene C) plus two
   bounding simulations. Consistent with H2's diagnosis: morue's
   PAWN_TABLE already prices advancement; an additional positive term
   double-counts on this label distribution. The decisive-bucket gains
   (−5.6..−10.2cp at ≥500) are real but ~5–10× smaller than the
   equal/endgame damage.
3. **If the blockaded-passer idea is pursued, pre-register it as
   penalty-only with a guards-only bar** (H1-style: no-regression +
   any consistent improvement), NOT the −3% endgame target — the
   simulated ceiling (§7) makes the −3% bar unreachable. Measure
   per-color signed bias first (§5 method); consider a
   rank-dependent table. Expected effect size: ~0.4–0.6cp full dev,
   ~1–2cp endgame — publishable as a small positive or a honest
   negative, not as a target-passer.
4. Redirect effort to scout2 ideas with larger simulated/plausible
   ceilings and different buckets: #1 threat matrix (decisive),
   #2 safe-check king safety (middlegame), #4 pawn-ending scale-UP,
   #5 material-magnitude scaling.

## 10. EXPERIMENTS.md-ready entry (repo template)

### E5-a2/E5-a3 — passed-pawn variants after gene A screen failure (local screen)
- Date: 2026-12-31/2026-01-01
- Commit: e5-a2 `7c98d11`, e5-a3 `f1eedcf` (both pushed, unmerged); reference main `4546630`
- Hypothesis: smaller/removed passer genes (halved table no unstoppable; gene C no interactions) fix gene A's equal/endgame overshoot while keeping decisive gains
- Change: src/eval.rs passed-pawn term variants (see branch diffs)
- Fast loop (local static_mae.py dev, n=46,553, validated to the decimal vs canonical + gene A pookie reproduction): e5-a2 full 138.613→140.081 (+1.06%), equal 107.304→109.508 (+2.05%), endgame 158.430→160.040 (+1.02%); e5-a3 full →142.029 (+2.46%), equal →112.148 (+4.51%), endgame →165.201 (+4.27%). All three pre-registered criteria FAIL for both. Decisive buckets improve (−5.6..−10.2cp at ≥500); ρ 0.301 (e5-a2) / sign 0.762 (e5-a3) batch-best.
- Slow loop: not run (fastgate gated on static pass; static failed)
- Decision: **revert both, do not merge**; positive passed-pawn-bonus line closed (4th negative result after E1-H2). Blockaded-passer idea: distinct only as penalty-only on main; simulated ceiling endgame −1.8cp (best flat c≈60) — pre-register guards-only if pursued.
- Artifacts: this log; branch `e5-a-local-screen`; PR #15; scripts in `experiments/e5/e5a-local-screen/`; per-position scores `/tmp/e5screen_scores.tsv` (ephemeral, regenerable); binaries `/tmp/e5screen-bin/`
- Notes: negative result, recorded per repo policy. Local screen reproduced canonical main and gene A's pookie failure to the decimal before variant runs.

## 11. Artifacts & reproduction

- This log + scripts: branch `e5-a-local-screen`, PR #15
  (https://github.com/thibthibaut/morue/pull/15). Variant branches
  `e5-a2`/`e5-a3` untouched; nothing merged.
- Scripts (in `experiments/e5/e5a-local-screen/`): `e5screen_buckets.py`
  (classification + 4-engine scoring), `e5screen_sim.py` (Simulation A),
  `e5screen_exact.py` (precise MAE/threshold/verdict arithmetic +
  per-color bias), `e5screen_penalty_sim.py` (Simulation B sweep).
- Ephemeral local artifacts: `/tmp/e5screen_scores.tsv` (per-position
  scores, regenerable via `e5screen_buckets.py`),
  `/tmp/e5screen-bin/{ref,a1,a2,a3}` (binaries for any master-authorized
  fastgate).
- Reproduce a screen: `git worktree add --detach /tmp/w origin/e5-a2 &&
  cd /tmp/w && cargo build --release`, then `python3
  /Users/thibaut/ws/morue/tools/static_mae.py --engine
  /tmp/w/target/release/moruesec --tsv /tmp/sample_dev.tsv --jobs 8`
  (run only with a CPU token; jobs≤2 during throttles).

*Generated by Mistral Vibe. Co-Authored-By: Mistral Vibe <vibe@mistral.ai>*
