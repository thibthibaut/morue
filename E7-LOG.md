# E7 LOG — small, simple eval heuristics not yet tried

- Date: 2027-01-01 (session date; local Apple Silicon, NO pookie/ssh use)
- Worktree: `/Users/thibaut/ws/morue-e7`, branch `e7`, base `4546630` (main)
- Reference binary: `/Users/thibaut/ws/morue-main-ref/moruesec`
- Idea sources: `experiments/e4/e4-research-eval.md` (Fruit/CPW weights),
  `experiments/icca-scout.md`; failure history: `EXPERIMENTS.md`,
  `BASELINE_E5.md`, `experiments/e5/*`.
- Mission constraint honored: terms stay SMALL (E1/E2 lesson: single
  classic terms move metrics ~0.1–0.7%; hand-picked weights keep
  missing; E6-b Texel calibration may re-tune later). The job here is
  testing whether each TERM helps at all, not finding the perfect
  weight.

## Term picks (3 of the 5 offered)

| # | Term | Start genes | Source |
|---|---|---|---|
| T1 | Rook on the 7th rank, tapered | +20 mg / +40 eg per rook (Fruit) | e4-research §1.4 |
| T2 | Bad bishop, conservative | −10 cp per own pawn on the bishop's color, capped at 3 pawns (−30 max per bishop), flat | e4-research §1.6 (typical −10..−20 scaled; Fruit −50 blocked is the aggressive end) |
| T3 | King tropism light, mg only | per own N/B/R/Q near the ENEMY king: Chebyshev d∈1..=3, weight Q6/R3/N2/B2 (Kaufman 6:3:2 ratio) × (4−d), per-side cap 24 cp, tapered to eg 0 | e4-research §1.11 (Crafty tropism, clamped) |

**Skipped (documented, not tried):**
- **Tempo bonus** — breaks the eval contract: the eval is
  turn-INDEPENDENT, White-perspective (pinned by
  `test_eval_turn_independence_and_kingless` and relied on by
  `tools/static_mae.py`, which compares `--eval` output directly
  against White-perspective labels). A tempo term would need the side
  to move inside `evaluate()`, negate the harness comparison for
  black-to-move FENs, and rewrite the pinned turn-independence tests —
  an invasive contract change, not a "small simple term". Skipped per
  the task's own escape hatch.
- **Tarrasch rule** — needs passed-pawn detection; E5-a's passer term
  (rank bonus + king distance + unstoppable) FAILED the pookie screen
  (see EXPERIMENTS.md E5 record / e5a log), and a "minimal local
  passer check" would re-introduce exactly the machinery that failed.
  Skipped per the task's own escape hatch ("or skip this one").

## Pre-registered targets (written BEFORE any implementation/measuring)

Guard bands (BASELINE_E5 static bands, SE ≈ 0.5 cp over 46,553 dev
positions): full dev MAE within **+0.5%** (≈ +0.7 cp on 138.6); no
bucket regresses by more than **+2%**; Spearman within **−0.005**;
sign within **−0.003**.

- **T1 target (one line):** endgame (<10 pieces) bucket MAE improves
  or stays within the +0.5% band, with full MAE and every other
  bucket inside the guard bands.
- **T2 target (one line):** full dev MAE improves or stays within the
  +0.5% band, with the equal (|label|<100) bucket not regressing >+2%.
- **T3 target (one line):** >=20-pieces bucket MAE improves or stays
  within the +0.5% band, with full MAE inside guards and rho/sign not
  dropping.

**Keep rule (H1-style, per the E2 conclusion "no-regression + any
consistent improvement"):** a term is KEPT iff (a) all guard bands
pass AND (b) at least one improvement beyond noise: target-bucket MAE
−>0.5%, OR full MAE −>0.5%, OR Spearman +≥0.003, OR sign +≥0.003.
Otherwise REVERT — a term that measures flat everywhere does not earn
its code complexity. The final variant combines the kept terms and is
re-screened as a whole against the same rule vs baseline.

**Per-term local guards (before any screen):** pinned values
hand-computed in test comments + cross-checked against the binary's
`--eval` mode; mirror symmetry (color mirror negates); turn
independence; win-flip counterexample (a clear win must not be
flipped/flattened by the term); bench d6 vs reference (no |Δ|>100 cp,
no bestmove flips, mates preserved); oracles (KRK mate, stalemate);
self-play 8 games vs greedy (must not lose).

## Baseline (measured pre-implementation, branch e7 @ 4546630)

`python3 tools/static_mae.py --engine target/release/moruesec --tsv
/tmp/sample_dev.tsv --jobs 8` (full dev, 46,553 positions):

| metric | value |
|---|---|
| full MAE | **138.6** |
| equal (\|label\|<100, n=38,921) | **107.3** |
| 100–500 (n=5,544) | 216.4 |
| ≥500 (n=2,088) | 515.8 |
| ≥20 pieces (n=16,114) | 122.0 |
| 10–19 (n=18,595) | 140.4 |
| <10 endgame (n=11,844) | **158.4** |
| Spearman rho | **0.300** |
| sign (\|label\|≥100, n=7,632) | **0.760** |

Matches the canonical main numbers exactly (138.6 / 107.3 / 158.4 /
rho 0.300 / sign 0.760); probe FENs byte-identical to the reference
binary. `cargo test --release` and clippy clean on the unmodified
base (verified before first edit).

## Per-term results

### T1 — Rook on the 7th rank — **REVERT** (no gene helps)

Implementation (patch preserved at `/tmp/e7_T1_rook7th.patch`, not
committed): `rook_seventh_bonus()` wired into the piece loop; the king
taper was generalized into a shared `tapered_value(mg, eg, phase)`
(arithmetic-identical, pinned by the existing king tests) and
`KING_TAPER_CAP` renamed `PHASE_TAPER_CAP`. +2 tests
(`test_eval_rook_seventh`, `test_eval_rook_seventh_mirror_symmetry`),
141+4 pass, clippy clean. Pins hand-computed and binary-verified:
Ra7 vs bare kings = 540 (ref 505; phase 500 → tapered 35), black
mirror −540, phase-cap FEN = 1420 (ref 1400; mg +20 exact at phase ==
2400), turn-independent, rook-a1 control unchanged at 500, symmetric
both-7th FEN cancels to 0. Win-flip counterexample: decisive scores
stay decisive (max |Δ| = +40/ rook). Bench d6 vs reference: all
scores/bestmoves identical, nodes ±0.1%, KRK mate3 e2f3 preserved
(15438 nodes both); oracles: KRK d1/d3 cp 551/553 vs ref 516/518 (the
+35 is the term firing on Rb7 — working as designed), stalemate
byte-identical; self-play 8W 0D 0L vs greedy.

Fast screens (full dev, 46,553; baseline 138.6 / 107.3 / 158.4 /
rho 0.300 / sign 0.760):

| gene | full | equal | <10 eg | ≥20pc | 10–19 | rho | sign | verdict |
|---|---|---|---|---|---|---|---|---|
| A +20/+40 (Fruit) | 139.0 (+0.29%) | 107.9 | **159.5 (+0.69%)** | 122.0 | 140.7 | 0.301 | 0.762 | target bucket regressed beyond +0.5% band |
| B +10/+20 | 138.7 (+0.07%) | 107.5 | 158.9 (+0.32%) | 122.0 | 140.4 | 0.300 | 0.761 | flat-to-worse everywhere |
| C +20/+0 (mg only) | 138.6 (flat) | 107.4 | 158.6 (+0.13%) | 122.0 | 140.3 | 0.301 | 0.762 | flat; decisive buckets −0.14%/−0.17% (below 0.5% bar) |

Gene A also improved the ≥500 bucket (515.8→514.3) and 100–500
(216.4→216.1) — the term has a mild decisive-position signal — but
the endgame bucket (the pre-registered target) regressed beyond the
band at Fruit weights and no gene produced any improvement beyond
noise on a pre-registered metric. **REVERT per the keep rule.**
Reading: the ROOK_TABLE already prices the 7th rank (+5..+10), so the
marginal information is thin, and rook endgames are drawish — eg
bonuses add noise on drawn positions (same failure shape as E1-H1's
full-strength EG king table). Gene retries exhausted (2 of 2 allowed).

### T2 — Bad bishop — **KEEP** (term helps, robust across genes)

Implementation (patch preserved at `/tmp/e7_T2_badbishop.patch`):
`bad_bishop_penalty()` — one 64-square scan counting own pawns and
bishops per side and square color ((file+rank)%2, a1 = dark), then
−10 cp per own pawn on the bishop's color capped at 3 pawns (−30 max
per bishop), flat, White-perspective. +2 tests
(`test_eval_bad_bishop`, `test_eval_bad_bishop_mirror_symmetry`),
141+4 pass, clippy clean, NO existing pin changed (all pre-existing
test FENs are bishop-free or symmetric). Pins hand-computed and
binary-verified: Bc1+Pb2 = 420 (ref 430), cap pin Bc1+4 dark pawns =
695 (ref 725, min(4,3)×10), color-specificity control Bf1+same pawns
= 725 unchanged, black mirror −420, symmetric cancellation 0,
turn-independent, win-flip counterexample +1575 (ref +1605) stays a
clear win. Bench d6 vs reference: all |Δ| ≤ 30 cp, zero bestmove
flips, KRK mate3 + stalemate oracles byte-identical; self-play 8W 0D
0L vs greedy.

Fast screens (full dev; baseline 138.6 / 107.3 / 158.4 / 0.300 /
0.760):

| gene | full | equal | 100–500 | ≥500 | ≥20pc | 10–19 | <10 eg | rho | sign |
|---|---|---|---|---|---|---|---|---|---|
| A −10 cap 3 (start, KEPT) | **137.9 (−0.51%)** | **106.3 (−0.93%)** | 217.0 (+0.28%) | 516.6 (+0.16%) | **121.0 (−0.82%)** | **139.8 (−0.43%)** | **157.7 (−0.44%)** | 0.300 | 0.760 |
| B −8 cap 3 | 137.9 | 106.4 | 216.8 | 516.4 | 121.0 | 139.8 | 157.9 | 0.300 | 0.762 |
| C −10 cap 4 | 137.8 | 106.2 | 216.8 | 516.7 | 120.8 | 139.7 | 157.7 | 0.300 | 0.759 |

All guards pass at every gene (no bucket regresses >+2%; worst is
+0.28%); full MAE improves beyond the 0.5% bar at every gene and
4 of 6 buckets improve consistently — the pre-registered keep rule is
met. The term helps robustly (gene choice moves full MAE by only
0.1 cp); the start gene A is kept (sign flat at 0.760, no gene
shopping — E6-b calibration can re-tune later). Same shape as E2-c
(−0.65% full MAE), which was revived as a KEEP candidate under the
H1-style rule.

### T3 — King tropism light — **KEEP at the 2× gene** (term helps weakly and consistently; gene choice disclosed)

Implementation (commit `10c0150`, on top of T2): `king_tropism()` —
two 64-square scans (king squares, then per-piece Chebyshev distance
to the ENEMY king); own N/B/R/Q at distance 1..=3 earn
weight × (4−d) with weights Q12/R6/N4/B4 (Kaufman 6:3:2 ratio at the
kept 2× gene), per-side cap 24 cp, tapered to eg 0 via the shared
`tapered_value()` (the king-taper interpolation generalized;
`KING_TAPER_CAP` → `PHASE_TAPER_CAP`, arithmetic identical, pinned by
the existing king tests). +2 tests (`test_eval_king_tropism`,
`test_eval_king_tropism_mirror_symmetry`); one existing pin updated
with disclosed hand-computation (Ruy Lopez 15 → 19: Bb5 at Chebyshev
3 from ke8). 143+4 pass in the combo, clippy clean.

Pins hand-computed and binary-verified at the kept gene: Qd7 adjacent
to ke8 = 924 (ref 900; 36 units capped to 24, phase 2900 → mg exact),
turn-independent; Re7 adjacent at phase 500 = 513 (ref 510; 18 units
→ 18·500/2400 = 3); cap pin Qd7+Re7 = 1424 (ref 1410; 54 units → 24 →
14; uncapped would be 1441); black mirror −924; radius edge Nd4 at
d=4 = 340 unchanged; win-flip counterexample +924 stays decisive.
Dead-draw behavior at the 2× gene (disclosed, E5-c lesson): KBvK with
bishop at d=2 = 336 (ref 335, +1), KNNvK with both knights at d=2 =
669 (ref 665, +4) — pinned in tests with an explicit ≤ +4 bound. The
pre-registered start gene truncates all of these to exactly +0.

Bench d6 vs reference (kept gene): all |Δ| ≤ 5 cp, zero bestmove
flips, KRK mate3 e2f3 preserved; oracles byte-identical (stalemate
cp0 e6f7, 974 nodes); self-play 8W 0D 0L vs greedy.

Fast screens (full dev, precise 5-decimal; baseline full 138.6132 /
eq 107.3045 / 100–500 216.3712 / ≥500 515.7581 / ≥20pc 122.0190 /
eg 158.4295 / rho 0.29954 / sign 0.75956):

| gene | full | eq | 100–500 | ≥500 | ≥20pc | eg | rho Δ | sign Δ |
|---|---|---|---|---|---|---|---|---|
| start Q6/R3/N2/B2 cap24 | 138.5547 | 107.4197 | 215.7569 | 513.9353 | 121.8370 | 158.6902 | +0.00211 | +0.00197 |
| **2× Q12/R6/N4/B4 cap24 (KEPT)** | 138.5903 | 107.6251 | 215.1668 | 512.4693 | 121.7575 | 158.9768 | **+0.00372** | **+0.00485** |
| start weights, cap 40 | 138.5556 | 107.4207 | 215.7576 | 513.9353 | 121.8366 | 158.6922 | +0.00211 | +0.00197 |

Reading: every gene improves rho, sign, both decisive buckets and the
≥20pc target bucket vs baseline — the TERM's direction is robust — but
only the 2× gene clears the pre-registered +0.003 rho/sign bars
(start gene is sub-threshold; cap 40 is bit-identical to cap 24 at
start weights, proving the cap is inactive there). Kept gene costs:
eq +0.30% and eg +0.35% (both within the +2% band) and the +1..+4 cp
dead-draw inflation above. Caveats for the master agent: the effect
sits at the noise edge (SE(rho) ≈ 1/√46553 ≈ 0.005); the start gene
(Q6/R3/N2/B2, cap 24) is the conservative alternative with clean
dead-draw truncation — one sed on the three weight lines reproduces
it; E6-b calibration should re-tune this term either way.

### Combo (T2 + T3, branch head `10c0150`) — **KEEP, every bucket improves**

Precise screen vs baseline: full **137.8346 (−0.56%)**, eq **106.5965
(−0.66%)**, 100–500 **215.7199 (−0.30%)**, ≥500 **513.3238 (−0.47%)**,
≥20pc **120.7449 (−1.04%)**, 10–19 **139.6 (−0.57%)**, eg **158.2765
(−0.10%)**, rho **0.30342 (+0.0039)**, sign **0.76336 (+0.0038)**.
The terms are complementary: T2's eq/eg gains offset T3's eq/eg costs
(T3 alone regressed eq/eg; the combo improves both), while T3
supplies the ranking-metric gains. All guards green: 143+4 tests,
clippy clean, bench d6 |Δ| ≤ 35 cp with zero bestmove flips, KRK
mate3 + stalemate oracles byte-identical, self-play 8W 0D 0L vs
greedy, **fastgate d4 vs reference 49.2% (89.5/182, within noise;
T2-only fastgate also 49.2%)** on a 91-FEN file (tools/endgame_suite
+ 40 dev-sample FENs, colors reversed, deterministic fixed depth).

## Verdicts summary

| term | verdict | key numbers (full dev vs baseline 138.6 / 107.3 / 158.4 / 0.300 / 0.760) |
|---|---|---|
| T1 rook on 7th | **REVERT** | best gene (mg-only +20/+0): full 138.6 flat, eg 158.6 (+0.13%); Fruit +20/+40 regressed the eg target bucket to 159.5 (+0.69%); no gene improved any pre-registered metric beyond noise |
| T2 bad bishop | **KEEP** (commit `df106ee`) | full 137.9 (−0.51%), eq 106.3 (−0.93%), ≥20pc 121.0, 10–19 139.8, eg 157.7; robust across 3 genes; rho/sign flat |
| T3 king tropism light | **KEEP at 2× gene** (commit `10c0150`) | rho +0.0037, sign +0.0049 (bars: +0.003), ≥20pc −0.21%, decisive buckets −0.56%/−0.64%; disclosed: eq +0.30%, eg +0.35%, dead draws +1..+4 cp; start gene = conservative alternative |
| combo T2+T3 | **KEEP** (branch head) | full 137.8 (−0.56%), **every bucket improves**, rho 0.303, sign 0.763, fastgate d4 49.2% (noise) |

Skipped per the task's escape hatches: tempo (breaks the
turn-independent White-perspective eval contract — would require
harness + pinned-test changes, not a small term) and Tarrasch (needs
passed-pawn detection; E5-a's passer branch failed screening).

## Reproduce

- Baseline/combo screens: `python3 tools/static_mae.py --engine
  <binary> --tsv /tmp/sample_dev.tsv --jobs 8` (canonical main =
  138.6 / 107.3 / 158.4 / rho 0.300 / sign 0.760; verified
  byte-identical to `/Users/thibaut/ws/morue-main-ref/moruesec`
  before the first edit).
- Precise 5-decimal metrics: `/tmp/e7_precise.py <binary>...`
  (ephemeral; same buckets as static_mae.py plus 4-decimal MAEs).
- Fastgate: `PY_RUNNER="/Users/thibaut/.local/bin/uv run --with
  python-chess" tools/fastgate.sh <A> <B> 4 /tmp/e7_gate.fens 8 2`
  (91 FENs = tools/endgame_suite.fen + 40 dev-sample FENs; note the
  `~` in PY_RUNNER does not expand — use the absolute uv path).
- Per-term patches vs base preserved ephemerally at
  `/tmp/e7_T1_rook7th.patch` (reverted), `/tmp/e7_T2_badbishop.patch`
  (= commit `df106ee`), `/tmp/e7_combo.patch` (= branch head); T3
  gene binaries at `/tmp/e7_t3_{start,geneB,geneC}`.
- Local machine only (Apple Silicon); no pookie/ssh use. The sealed
  heldout set was NOT touched — master-agent screens remain the
  accept/reject signal per the repo ship rule.
