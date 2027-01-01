# E7b LOG — scout2 round-2 terms: blocked passer penalty, pawn-ending scale-UP, material-magnitude scaling

> **CANDIDATE STATUS (branch `e7b-t1-occupied`, code head `86dddd8`, actual branch base/merge-base `17665d23e37aca8b97d7fb41393835ddd6ad5685`):**
> the advance candidate is now **T1-retry2 "occupied-only"** — see the candidate addendum at the end of this log.
> The T1-start **KEEP** verdict below is the implementer's pre-review record; T1-start remains **DO-NOT-SCREEN**
> (reviewer-confirmed own-defended over-penalty). This branch is **CANDIDATE — NOT MERGE APPROVED**;
> gates G1/G2/R5 in the addendum are pre-committed, not run (no CPU token granted). The G1 suite
> source archive is separately pinned to `e50bf80f62a2617fcd12fcaa15c6248be823f2d5`; that archive
> pin is NOT a claim about the branch base (corrected in R4).

- Date: session date (local Apple Silicon; NO pookie/ssh use; master
  exclusive window respected — no pookie movetime gates)
- Worktree: `/Users/thibaut/ws/morue-e7b`, branch `e7b`, base
  `origin/main @ 4546630` (same commit as E7's base; PR #8/e7 under
  review is NOT merged and NOT touched by this experiment)
- Reference binary: `/Users/thibaut/ws/morue-main-ref/moruesec`
- Idea source: `experiments/scout2.md` (round-2 scout: Voraxis,
  Rust-In-Pieces, rusty-rival, lemonate, Alexandria tuned weights)
- Constraints honored: zero dependencies, allocation-free eval
  (stack counters only), turn-independent White-perspective eval,
  mirror-symmetric terms. Terms tested ONE AT A TIME, one gene at a
  time, each with a pre-registered target below (written before any
  term measurement). Honest negative results will be published.

## The three terms (fixed by the task; scout2 idea numbers)

| # | Term | scout2 idea | Start gene (pre-registered) |
|---|---|---|---|
| T1 | Blocked/blockaded passed-pawn penalty | #3 (Voraxis eg blockaded table negative; rusty-rival −54/−51) | flat **−20 cp** per blockaded passer, both phases |
| T2 | Pawn-ending scale-UP | #4 (RIP SPSA `endgame_scale_pawn_ending = 182%`) | score **×182/100** when phase == 0 (no non-pawn material either side) |
| T3 | Material-magnitude final-eval scaling | #5 (lemonate `(700 + npm/32 + 8×pawns)/1024`; Alexandria `(22400+mat)/32/1024`) | **lemonate formula exactly**: `total × (700 + phase/32 + 8×pawns) / 1024` |

### Term definitions (fixed pre-implementation)

- **T1 passer** (minimal local, E5-a style): a pawn with no enemy pawn
  on the same or adjacent files on any rank ahead, AND no own pawn
  ahead on the same file (back-twin-of-doubled exclusion, E4 pitfall).
  **Blockaded**: the stop square (directly ahead) is occupied by any
  piece OR attacked by an enemy piece (`board.is_square_attacked`,
  pub helper). Pawns on their promotion rank (illegal FENs) are
  skipped (stop square off-board). Note: for a true passer no enemy
  PAWN can attack the stop square (such a pawn would sit ahead on an
  adjacent file, contradicting passer status) — the control check
  effectively means enemy pieces/king.
- **T2 gate**: `game_phase(board) == 0` — no non-pawn material on
  either side (pure K+P endings). Scale applies to the final total.
- **T3 scale**: `phase` = non-pawn material both colors (already
  computed in `evaluate()`); `pawns` = total pawn count both colors.
  Applied to the final total (after all terms). Integer division
  truncates toward zero (monotone in score).

## Pre-registered targets (BEFORE any term measurement)

Guard bands (BASELINE_E5 static bands + E6-b amendment A6 lesson):
full dev MAE within **+0.5%**; no standard bucket regresses **>+2%**;
Spearman within **−0.005**; sign within **−0.003**. For scaling terms
(T2/T3) additionally: **rho and sign must not drop** (the E6-b
PST_SCALE shrink-toward-zero risk: MAE can improve while ranking
metrics and decisive buckets degrade — that combination is a REJECT,
not a keep).

- **T1 target:** blocked_passer sub-bucket (n=15,343) MAE improves
  **>0.5%** vs baseline, with full dev MAE within +0.5% and no
  standard bucket >+2%.
- **T2 target:** pawn_ending sub-bucket (n=1,794) MAE improves
  **>0.5%** vs baseline, full within guards, rho/sign not dropping.
- **T3 target:** endgame (<10 pieces) bucket MAE improves **>0.5%**
  vs baseline OR stays within the +0.5% band with rho/sign improving;
  decisive (≥500 label) bucket must not regress >+2% (both directions
  pre-registered per the scout); rho/sign must not drop (A6 guard).

**Keep rule (same as E7):** a term is KEPT iff (a) all guard bands
pass AND (b) at least one improvement beyond noise: target-bucket MAE
−>0.5%, OR full MAE −>0.5%, OR Spearman +≥0.003, OR sign +≥0.003.
Otherwise REVERT (published as a negative result). One gene at a
time; a missing gene gets at most 2 pre-declared retries.

**Retry genes (pre-declared):**
- T1: (a) −10 flat; (b) occupied-only blockade (drop the
  enemy-control check).
- T2: (a) ×150/100; (b) ×128/100.
- T3: (a) base 700→500 (stronger shrink); (b) pawns weight 8→16.

**Per-term local guards:** pinned values hand-computed in test
comments + cross-checked against the binary's `--eval`; mirror
symmetry (color mirror negates); turn independence; win-flip
counterexample (clear wins stay clear; for scales: score magnitude
monotone, sign preserved, and max realistic eval stays far below
MATE_SCORE/2 = 500_000 — no mate-band collision); bench d6 vs
reference (no |Δ|>100 cp, no bestmove flips, mates preserved);
oracles (KRK mate, stalemate); self-play 8 vs greedy; fastgate A/B
for any KEEP.

## Baseline (measured pre-implementation, branch e7b @ 4546630)

Full dev (`tools/static_mae.py`, 46,553 positions) — canonical:
full **138.6** / equal **107.3** / 100–500 216.4 / ≥500 515.8 /
≥20pc 122.0 / 10–19 140.4 / <10 endgame **158.4** / rho **0.300** /
sign **0.760**. 139+4 tests pass, clippy clean, binary byte-identical
to the reference on probe FENs.

Sub-buckets (classifier: `/tmp/e7b_buckets.py`, python-chess;
baseline scored with the reference binary):

| sub-bucket | n | baseline MAE |
|---|---|---|
| pawn_ending (only K+P on board) | 1,794 | **104.24** |
| blocked_passer (≥1 blockaded passer, T1 definition) | 15,343 | **157.22** |
| passer_any (≥1 passer) | 22,117 | 161.84 |

## Per-term results

### T1 — Blocked/blockaded passed-pawn penalty — **KEEP** (T1-start −20 flat + control; strongest single-term result of E7/E7b so far; pre-review record — candidacy moved to T1-retry2, see addendum)

Implementation (patch `/tmp/e7b_T1_blockedpasser.patch`): 
`blocked_passer_penalty()` — per pawn: passer scan (ranks ahead on
same/adjacent files; enemy pawn anywhere ahead or own pawn ahead on
the same file kills passer status), then blockade check (stop square
occupied OR `square_attacked_by(stop, enemy)`). Plus
`square_attacked_by()` — an allocation-free attack check (pawns,
knights, king, slider ray-walks; the board's `attackers_to` builds a
Vec, which the allocation-free eval constraint forbids). +2 tests
(`test_eval_blocked_passer`, `test_eval_blocked_passer_mirror_symmetry`),
141+4 pass, clippy clean, NO existing pin changed. Pins verified by
delta vs the reference binary: enemy rook on stop −20 (ref −375 →
−395), enemy knight controlling an empty stop −20 (ref −175 → −195),
free passer control Δ0 (125), own rook on stop −20 (ref 625 → 605),
doubled back-twin exclusion Δ0 (180), black mirror +20 (negates),
turn-independent, win-flip counterexample +520 → +500 stays decisive.
Bench d6 vs reference: all |Δ| ≤ 20 cp (the pawn_endgame −20 is the
term working: the black king approaches to blockade the passer inside
the tree), zero bestmove flips, KRK mate3 + stalemate oracles
byte-identical; self-play 8W 0D 0L vs greedy.

Fast screens (full dev; baseline 138.6 / 107.3 / 158.4 / 0.300 /
0.760; sub-bucket baselines: blocked_passer 157.22, pawn_ending
104.24, passer_any 161.84):

| gene | full | equal | 100–500 | ≥500 | ≥20pc | 10–19 | <10 eg | rho | sign | blocked_passer (target) |
|---|---|---|---|---|---|---|---|---|---|---|
| T1-start −20 flat + control | **137.7 (−0.65%)** | **105.8 (−1.40%)** | 217.1 (+0.32%) | 520.7 (+0.95%) | 121.7 | **139.6 (−0.57%)** | **156.4 (−1.26%)** | 0.298 (−0.002) | 0.759 (−0.001) | **154.41 (−1.79%)** |
| T1-retry1 −10 flat + control | 138.0 (−0.43%) | 106.4 | 216.7 | 518.2 | 121.8 | 139.8 | 157.3 | 0.299 | 0.760 | 155.43 (−1.14%) |

All guards pass at T1-start (worst bucket regression +0.95% on ≥500,
within +2%; rho −0.002 within −0.005; sign −0.001 within −0.003).
The pre-registered target (blocked_passer sub-bucket −>0.5%) is met
decisively (−1.79%), full MAE improves beyond the 0.5% bar, and the
endgame bucket improves −1.26%. Gene B confirms the direction is
robust; T1-start (the pre-registered start) is stronger on every
metric, so no gene-shopping occurred. **KEEP T1-start** (pre-review record; candidacy moved to T1-retry2). Note: rho/sign
tick down slightly (−0.002/−0.001, within bands) — disclosed; the
master agent's heldout screen decides.

### T2 — Pawn-ending scale-UP — **REVERT** (direction refuted on this dataset; honest negative result)

Implementation (patch `/tmp/e7b_T2_pawnscaleUP.patch`, not committed):
final score × NUM/DEN when `phase == 0 && pawn_count > 0` (gate
refined from the pre-registered phase==0 shorthand to require ≥1
pawn — KvsK is not a pawn ending; disclosed before any T2
measurement; matches RIP's separate no-pawn drawish scale). +2 tests
(`test_eval_pawn_ending_scale_up`,
`test_eval_pawn_ending_scale_mirror_symmetry`); 4 existing pin tests
updated with hand-computed scale arithmetic (piece_values P cases
95→172/105→191, capture 125→227, promotion 150→273/−150→−273,
en_passant 5→9/130→236 — all verified against the binary); 141+4
pass, clippy clean. Pins: KPK 70→127, mirror −70→−127 (truncation
toward zero negates exactly), turn-independent, gate controls
(knight added 357 unchanged, bare kings 10 unchanged), extreme
pawn ending 1200→2184 ≪ MATE_SCORE/2 (no mate-band collision).
Bench d6: all non-pawn-ending positions BYTE-IDENTICAL to reference
(gate closed; the uniform scale is monotone so ordering/nodes are
preserved), pawn_endgame cp95→172 (term working, |Δ|=77<100,
bestmove unchanged); oracles byte-identical; self-play 8W 0D 0L.

Fast screens (full dev; pawn_ending sub-bucket baseline 104.24):

| gene | full | equal | <10 eg | rho | sign | pawn_ending (target) |
|---|---|---|---|---|---|---|
| A ×182/100 (RIP published) | 140.0 (**+1.01%**) | 109.1 | 162.6 (**+2.65%**) | 0.298 | 0.760 | 140.91 (**+35.2%**) |
| B ×150/100 (retry a) | 139.5 (+0.65%) | 108.4 | 161.0 | 0.299 | 0.760 | 126.47 (+21.3%) |
| C ×128/100 (retry b) | 139.1 (+0.36%) | 107.9 | 159.8 | 0.299 | 0.760 | 116.41 (+11.7%) |

The target-bucket regression is **monotone in the scale factor**
(104.24 → 116.41 → 126.47 → 140.91 for ×1.00/1.28/1.50/1.82): on
this dataset morue's pawn-ending scores are already too LARGE in
magnitude relative to the lichess cloud-eval labels, so scaling UP
is refuted at every gene, not merely mis-calibrated. **REVERT per
the pre-registered rule; retries exhausted (2 of 2).** Reading:
RIP's 182% was SPSA-tuned on their own eval against self-play game
results; morue's eval against lichess labels wants the opposite
direction in pawn endings (a scale <100% — the drawish direction
E5-b already covers). Published as a negative result; the patch is
preserved for the record. Known property noted for any future
scale-gated term: the gate creates a score discontinuity at the
last-piece-capture boundary.

### T3 — Material-magnitude final-eval scaling (IN PROGRESS — paused by CPU emergency; screen PENDING)

Implementation (working tree, uncommitted; WIP patch saved at
`/tmp/e7b_T3_matscale_WIP.patch`): final total ×
`(700 + phase/32 + 8×pawn_count)/1024` (lemonate formula exactly,
T3 start gene). `pawn_count` counter added to the existing piece loop;
scale applied to the final total after the bishop-pair bonus.
Color-agnostic factor → mirror symmetry / turn independence by
construction; truncating division preserves sign and monotonicity;
factor range ~0.68..1.1 on legal positions → no mate-band collision.

State at pause (CPU emergency, local load 67 — all my engine jobs
stopped, none were running; other agents' jobs left untouched):
- 13 existing pin tests updated with hand-computed scale arithmetic
  (new = trunc(old × scale_num/1024) per FEN); ALL 36 computed pins
  cross-checked against the new binary's `--eval` — 36/36 exact
  matches (table in `/tmp/e7b_t3_pins.py` output; script preserved).
- `cargo test --release`: **139+4 pass** (last run before pause);
  search tests unaffected (mate/stalemate/depth-3/pruning all pass).
- New T3 test (`test_eval_material_scale` + mirror test) NOT yet
  written; its pins already verified against the binary:
  KRK 500→349 (scale 715/1024), bare kings 10→6 (700/1024), KPK
  70→48 (708/1024), mirror −70→−48 (truncation toward zero negates
  exactly), 8-pawns-on-7th 1200→895 (764/1024, ≪ MATE_SCORE/2),
  turn-independent (349 both turns). One probe FEN was miswritten
  (e3 pawn instead of e4) — both binaries agreed (20 = 20), so the
  cross-check stands; the intended e4 pin will be re-verified on
  resume.
- PENDING on CPU token: write the T3 test, clippy, bench d6 vs
  reference, oracles, self-play 8 vs greedy, full-dev screen +
  sub-buckets, pre-declared retry genes if the target misses
  (base 700→500; pawns weight 8→16), then keep/revert per the
  pre-registered rule. A6 guard active: rho/sign must not drop
  (shrink-toward-zero risk) and the decisive bucket is watched.
- Prediction from T2's data (disclosed before measuring): morue
  overestimates thin-endgame magnitudes, so T3's shrink direction
  may help the endgame bucket — but plain-MAE gains from
  shrink-toward-zero are exactly the E6-b A6 trap; the rho/sign and
  decisive-bucket guards decide.

---

## E7b-T1 occupied-only (T1-retry2) — CANDIDATE addendum (e5b-review conditional-GO requirements)

Status: **CANDIDATE — NOT MERGE APPROVED.** Branch `e7b-t1-occupied`,
code head `86dddd8`; actual branch base/merge-base
`17665d23e37aca8b97d7fb41393835ddd6ad5685` (the earlier statement that
the second rebase targeted `e50bf80` was wrong and is corrected in R4).
Original T1-start remains **DO-NOT-SCREEN**. No engine work was run for
this addendum: all measured numbers below are from the previously
granted CPU-token run (sequential, jobs≤2); gates G1/G2/R5 are
**pre-committed, not run** (no token granted).

**Gene naming (unified in this revision):** T1-start = −20 cp with
blockade = stop occupied OR enemy-controlled (original start gene;
branch `e7b-t1` @ `f5d1ba1`; DO-NOT-SCREEN); T1-retry1 = −10 cp with
the same blockade definition (pre-declared retry (a)); T1-retry2 =
−20 cp occupied-only (pre-declared retry (b); THIS CANDIDATE; code
head `86dddd8`). This unifies the earlier single-letter row labels in
the T1 results table above with the addendum's labels, which
collided; T3's paused WIP keeps its own separate variant labels.

### R1 — Measured results (CPU-token run, branch e7b-t1-occupied)

- `cargo test --release -j 1`: **141+4 passed, 0 failed** (hand-computed
  pins −175 and own-defended probe −350 verified first try).
- `cargo clippy --release -j 1 -- -D warnings`: **clean**.
- Binary `--eval` probes: own-defended probe **−350** (= pre-term ref;
  T1-start scored −370), empty-attacked **−175** (T1-start −195),
  occupied **−395**, win-flip **+500**.
- Precise full dev (jobs2, `/tmp/e7_precise_j2.py`):
  `full=138.1257 eq=106.5469 100-500=216.7446 >=500=518.0187
  >=20pc=121.9091 eg=157.3463 rho=0.29913 sign=0.75839`.
- Target buckets (jobs2, `/tmp/e7b_buckets_j2.py`): blocked_passer
  n=15,343 **MAE=155.74** (baseline 157.22 → **−0.94%**); passer_any
  n=22,117 160.81 (161.84 → −0.64%); pawn_ending n=1,794 103.63
  (104.24 → −0.59%).

### R2 — 10–19pc bucket (required report; recovered from the measured log, no rerun) — CORRECTED in this revision

The precise screen script prints ≥20pc and <10pc but not 10–19pc, and
no CPU token was granted for a rerun, so the value is **recovered by
exact bucket algebra from the measured log** — not invented, not
rerun. With the piece-count partition (counts derived from
`/tmp/sample_dev.tsv` FENs using the scripts' own `piece_count`:
≥20pc n=16,114; 10–19pc n=18,595; <10pc n=11,844; N=46,553), the
identity N·full = n≥20·MAE≥20 + n10-19·MAE10-19 + n<10·MAE<10 gives
**10–19pc MAE = 139.9362 cp (n=18,595)**.

Matched-precision comparison (corrected): the canonical baseline
recovered by the SAME algebra from its own 4-decimal inputs is
140.3715, so the matched-precision delta is 139.9362 vs 140.3715 =
**−0.4353 cp = −0.31%** (the earlier revision compared 139.94 against
the 1-decimal printed 140.4 and quoted −0.33%; that mixed
precisions).

Error-bound correction: the earlier "±0.0002 cp" bounds ONLY the
propagation of the 4-decimal print rounding of the inputs; it is a
rounding-propagation bound, **not a total error bound**.

Additional disclosures (new in this revision):
- **Missing raw screen output**: the token-run screen printed
  aggregates only — no raw per-position score log was saved — so the
  recovery rests on printed aggregates. The pre-registered
  evidence-hygiene rerun (R5) will produce the raw aggregate log.
- **No ≥20pc/<10pc identity cross-validation for the candidate
  itself**: the candidate's ≥20pc and <10pc inputs come from a single
  aggregate print with no independent cross-check; the identity
  validations below were run on canonical and T1-start data, not on
  the candidate's own bucket values against an independent
  measurement.

Validations (all from existing logs, no engine):
- label-partition identity on T1-retry2's own measured numbers
  reproduces N·full to 0.00003 cp/position → zero ERROR lines (m=N)
  and exact count match;
- the same recovery on the canonical precise baseline gives 140.3715
  vs the directly printed 140.4 (`tools/static_mae.py`);
- the same recovery on T1-start's 1-decimal log gives 139.65 vs its
  directly printed 139.6 (within the ±0.20 1-decimal tolerance).
Recovery script: `/tmp/e7b_recover_1019.py`. Source: the measured
screen log in R1 + FEN-derived counts.

### R3 — Disclosures (all required)

- **Full-MAE clause NOT met**: full MAE improves only **−0.35%**
  (138.6132 → 138.1257), below the 0.5% beyond-noise bar.
- **The keep rests solely on the target bucket**: blocked_passer
  **−0.94%** (157.22 → 155.74, n=15,343) is the only beyond-noise
  improvement clause satisfied; full (−0.35%), rho (−0.00041) and sign
  (−0.00117) all fail their improvement clauses. All guard bands pass.
- **Gains vs T1-start roughly halved**: blocked_passer gain 1.48 cp vs
  T1-start's 2.81 cp (154.41); full-MAE gain 0.49 cp vs 0.93 cp
  (137.6855); 10–19pc 139.9362 vs T1-start's recovered 139.6544
  (+0.20% at matched precision; T1-start's directly printed value
  is 139.6); eg 157.35 vs T1-start's 156.42.
- **Residual point-negative metrics** (within guards, wrong
  direction): ≥500 bucket **+0.44%** (515.7581 → 518.0187), rho
  **−0.00041** (0.29954 → 0.29913), sign **−0.00117** (0.75956 →
  0.75839).
- **Semantic loss vs T1-start**: with the enemy-control check gone,
  empty stop squares controlled by an enemy king or minor piece are no
  longer penalized — including the classic king-blockade-on-an-empty-
  square pattern. Only physically occupied stop squares are penalized.
  This is the deliberate price of removing the reviewer-confirmed
  own-defended over-penalty (a protected e8=Q+ scored −20 under
  T1-start).

### G1 — PRE-COMMITTED fixed-depth gate (NOT RUN — no CPU token)

Pre-committed exactly per e5b-review's conditional GO, before any run:
- fixed depth **d6**, both binaries;
- **≥300 FENs, colors-reversed** (each FEN also evaluated with colors
  and side-to-move swapped);
- report **mean signed** and **mean absolute** cp deltas
  (candidate − reference);
- **count |delta| > 50 cp**;
- **zero bestmove flips** on FENs with |ref eval| ≥ 300 cp;
- **mates preserved** (mate scores remain mates);
- pass bars: **|mean signed delta| ≤ 5 cp** and **nps regression ≤ 3%**.

**Terminal-remedy amendment (review round 3, applied BEFORE any G1 run):**
the exact public suite is now **396 rows = 198 adjacent color-reversed
pairs**, SHA-256
`09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3`.
Four no-legal-move pairs (8 rows; SHA-256
`57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e`)
were excluded PAIR-WISE because the pre-committed d6 cp/nps gate is
undefined on terminal depth-0 nodes. The filter is exactly
`not any(board.legal_moves)` (checkmate/stalemate), **NOT**
`is_game_over()`; all 48 insufficient-material rows are preserved.
Strict variants recomputed with BOTH the validity and terminal filters
are unchanged: no-src **206 rows/103 pairs**, SHA-256
`ef38ea356f62b735fe226b101f492db716ba6a9a885ef5542a4e3db6d022db77`;
collections-only **172 rows/86 pairs**, SHA-256
`90e8ef133556c2e7806002f775d6cfa4f8a10e433919394b17f4a15c95a4e8c6`
(both drop zero terminal pairs).

The driver retains strict **depth>=1** semantics. Any `info string`
during position/go is FATAL (rejected-FEN stale-board fail-open guard);
`bestmove 0000` is FATAL. A log is complete ONLY with the final sentinel
`# G1-D6-COMPLETE rows=N suite_sha256=… engine_sha256=… depth=D`;
consumers must require it and match N, suite SHA, engine SHA, and depth.
Any failure/crash exits nonzero and leaves NO success sentinel.

**Master PRE-START comparator amendment (recorded before any G1 run):**
- The upcoming comparator invocation selects **`--nps-mode flag`**. An nps
  regression **>3% is a noise FLAG, not a sole GATE_FAIL**. `strict` remains
  available and preserves the original `nps regression <=3%` GATE_FAIL bar;
  `--nps-mode` is required with no default, so omission is a usage error
  (exit 2). This amendment does not apply retroactively to any completed run
  (none has occurred).
- Primary arm nps is **ratio-of-sums** over all 396 rows:
  `nps_arm = Σnodes / Σwall_s`, with
  `nps_regression = (nps_ref − nps_cand) / nps_ref` (positive = candidate
  slower). Per-row `nodes/wall_s` min/mean/max and the cp-cp-only aggregate
  are secondary reported statistics, not replacement gates.
- Mate preservation is strengthened to **identical kind + score + bestmove**.
  Mate/cp kind mismatches and mate/mate score or bestmove mismatches are
  strict GATE_FAIL; mate scores are never converted to cp. `n_mate_depth_diff`
  is report-only.
- **No other bar is altered**: inclusive `|ref score| >=300` zero-flip gate,
  `|mean signed| <=5cp`, report-only mean absolute delta and `|delta|>50`
  count, below-threshold bestmove differences, exact 398-line/header/FEN/
  order/sentinel/engine-SHA validation, and aggregate-only deterministic
  output remain as pre-committed. The implementation is
  `experiments/e7b/g1_compare_d6.py` under pr24-driver-review binding spec
  §0–7; its exact content SHA and full argv are pinned in
  `E7B-G1-R5-RUNBOOK-DRAFT.md` before any token.

### G2 — PRE-COMMITTED fresh-232k holdout bars (NOT RUN — no token; UNAUTHORIZED until the master attaches the final fresh-panel A7/Holm amendment)

Pre-committed before any run on the fresh 232,000-position holdout:
- full MAE **< baseline** (strict);
- no standard bucket regresses **> +2%** vs baseline;
- Spearman rho **≥ baseline − 0.005**;
- sign **≥ baseline − 0.003**;
- target clause: the blocked_passer classifier bucket improves,
  **if the classifier runs** on the holdout;
- **G2-additive |label| ≥ 300 guard (new in this revision)**: report
  n and MAE for the |label| ≥ 300 cp subset for both candidate and
  baseline on the fresh panel; guard: the candidate's subset MAE must
  not exceed the baseline's subset MAE by more than **+2%**
  (additive to the standard-bucket guard), with both n values
  reported;
- **one-shot / no-gene-shopping clause (new in this revision)**: G1
  and G2 are ONE-SHOT on the exact candidate (code head `86dddd8`).
  All pre-declared T1 variants are exhausted — T1-start (−20 +
  control), T1-retry1 (−10 + control), T1-retry2 (occupied-only −20,
  this candidate). No variant changes, no re-tuning, no re-rolls. If
  G1 or G2 fails its pre-committed bars => **REVERT the term entirely
  and publish the negative-result record**;
- **authorization correction (new in this revision)**: G2 remains
  **UNAUTHORIZED** until the master attaches the final fresh-panel
  A7/Holm amendment. The small A7 panel **excludes E7b**, so A7 does
  **not** directly govern G2 and no A7/Holm claim is made for E7b
  here; this corrects the earlier addendum wording that said "A7
  family/Holm rules still apply".

### R4 — Branch / hash record (current; base wording corrected in round 3)

- Branch `e7b-t1-occupied` was rebased TWICE: first onto `fdde0c3`, then
  onto **`17665d23e37aca8b97d7fb41393835ddd6ad5685`** (the PR #25 merge,
  a descendant of `e50bf80`). Earlier revisions incorrectly called the
  second target `e50bf80`; this record corrects that error. The actual
  merge-base with current `origin/main`
  (`233dff9c12b31237b0028033fb9939671f1f7973`) remains `17665d23…`.
  Round 3 did NOT rebase the branch.
- `git diff 17665d23e37aca8b97d7fb41393835ddd6ad5685..origin/main -- src/`
  is empty (verified in round 3). After each rebase the candidate src diff
  was verified byte-identical to the pre-rebase net diff; in round 3,
  `git diff 86dddd8..HEAD -- src/` and the working-tree src diff are both
  empty. The candidate remains exactly the reviewed occupied-only change
  — no `square_attacked_by` helper, no enemy-control check in code, no
  T2/T3 code.
- The **suite source archive** is separately pinned to full commit
  `e50bf80f62a2617fcd12fcaa15c6248be823f2d5` for deterministic public
  reproduction. This is an archive pin, NOT the branch base. Regeneration
  from both the `e50bf80` and `17665d23…` archives produced byte-identical
  396-row suites with SHA-256 `09192fc2…` and byte-identical 8-row terminal
  artifacts with SHA-256 `57eb2f56…`.
- Pinned code refs (stable across docs-only revisions): T1-start code
  `07f6229` (DO-NOT-SCREEN), checklist `35ec6cf`, T1-retry2 code head
  `86dddd8`. Docs/suite revisions sit on top: round-2 head `a6c2325`, then
  the round-3 commit; exact hashes are in `git log` and the PR record.
- Earlier hashes (superseded by rebases/amends, kept for audit):
  T1-start `36265e2`, checklist `6c90494`, T1-retry2 `fa52243`,
  docs `7c6a720`/`63fe476`/`3eb4a56`, base `fdde0c3`; pre-first-rebase
  head `30dca2a`.

### R5 — PRE-REGISTERED evidence-hygiene rerun / shared-G1+R5 token record (ONE shot; NOT RUN)

Exactly one rerun, pre-registered here before any run:
- object: the EXACT candidate binary (code head `86dddd8`; no variant
  changes, no re-tuning — this is evidence hygiene, not tuning);
- data: the public dev set `/tmp/sample_dev.tsv`, **n=46,553**, SHA-256
  `beeb97c70cfb9da93073ed682572edd2855889b7bd12089f3c6b9e3af2108fc6`
  (verified by `shasum -a 256` and `wc -l`; the same public dev used for
  all screens; NOT the sealed heldout, NOT the fresh panel);
- scorer: **final independently signed-off precise scorer**, pinned in
  this terminal-remedy revision:
  path `/Users/thibaut/ws/morue-master/tools/static_mae_precise.py`;
  SHA-256 `a27aa409761464582d4ac7c84e27d973138ae910783216a92165ae26c0bff700`
  (verified by `shasum -a 256`; this replaces the earlier "scorer SHA
  pending" placeholder rather than inventing a value);
- exact command (PRE-REGISTERED, NOT RUN), from
  `/Users/thibaut/ws/morue-e7b-t1`:

  ```sh
  python3 /Users/thibaut/ws/morue-master/tools/static_mae_precise.py \
      --engine ./target/release/moruesec \
      --tsv /tmp/sample_dev.tsv --jobs 2
  ```

  `--jobs 1` is also permitted; **jobs<=2** is a hard token condition.
  Before execution the shared token must reconfirm the candidate binary,
  scorer path/SHA, and dev TSV SHA above;
- output: the scorer's **raw AGGREGATE log only** (its six-decimal
  overall/bucket aggregates), so the R2 recovery can be cross-checked
  against raw aggregate output. **NO per-position scores are emitted or
  retained**;
- purpose: evidence hygiene only, not tuning and no gene changes. One
  shot; results are recorded whatever they show;
- authorization: **DO NOT RUN R5 YET**. It must share the later
  **master-approved G1+R5 token**, issued only after this new head passes
  review. This documentation pin is not a CPU token and grants no
  permission to execute the scorer.

## G1 public suite — construction record (updated in review rounds 2–3)

Status: current suite constructed, validated, reproduced, and verified;
**G1 itself NOT RUN** (requires a new master CPU token). No real engine,
build, G1/R5 screen, or sampling was executed for this record — only
text/file processing, pinned-archive regeneration, python-chess validation,
and synthetic fake-UCI tests under uv.

### Review round 2 findings and fixes (honest log)
- **Driver bug (found in review)**: `g1_run_d6.py` `__init__` called
  `_read_until` without the required `timeout_s` argument and crashed at
  startup; info/bestmove parsing was positional and could write rows with
  missing/malformed fields without a failing exit. Fixed: explicit
  timeouts at every call site, token-based parsing of
  depth/score/nodes/bestmove, suite-line shape validation before engine
  start, explicit pipe cleanup, and any missing/malformed result, EOF,
  timeout, or process error now exits NONZERO immediately without writing
  a row.
- **Rejected 484-row draft**: the first suite draft (previous revision's
  `experiments/e7b/g1_public_suite.fens`, sha256 `f7daa90b4073645725742bae8ceea57c5fb29af3bad48570c32b46f7a13451a1`,
  484 lines / 242 pairs) contained **80 invalid rows** per independent
  python-chess 1.11.2 validation: 6 malformed-syntax
  rows (rank-width-invalid board parts the loose pre-filter regex matched,
  e.g. `7/8/8/8/8/8/8/8`) and 74 well-formed-but-illegal rows (adjacent
  kings, impossible en-passant, etc. — intentional parser-test positions
  from src tests). All 80 are preserved in
  `experiments/e7b/g1_suite_rejected_rows.fens` (sha256 `d3dedabe9d559225b22f3826dee88bd0ba1857e97a419c8a76a07f86a0308b73`).
- **Synthetic fake-UCI tests added and run**
  (`experiments/e7b/test_g1_tooling.py`): 27 tests, 26 pass + 1
  environment-dependent skip, under both `uv run --with python-chess
  python3` and plain `python3`. Fake-engine modes cover ok/cp, mate,
  missing info, malformed depth, missing nodes, malformed bestmove,
  engine crash, stdout EOF, timeout, startup crash, malformed suite line,
  and bad engine path; plus parser unit tests and generator
  normalization/reversal/validation tests. All fake engines and
  temporaries are cleaned up (0 lingering processes verified).

### Review round 3 — terminal-position remedy and fail-closed driver (master ruling)

- **Pair-wise terminal exclusion**: removed ONLY pairs where either form
  has `not any(board.legal_moves)` (explicit checkmate/stalemate). The
  pre-committed d6 cp/nps gate is undefined on terminal depth-0 nodes.
  `is_game_over()` was deliberately NOT used: on the 404-row pre-terminal
  draft it would drop 56 rows (8 no-legal-move + 48 insufficient-material)
  and incorrectly leave 348 rows. The actual filter removed exactly 8
  rows / 4 pairs and preserved all 48 insufficient-material rows.
- **Exact removed rows** (annotations below are not part of the artifact;
  `experiments/e7b/g1_suite_terminal_rows.fens` contains only the eight
  FEN lines, in this order):

  ```text
  # pair 1 — checkmate / checkmate
  1R3k2/2R5/8/8/8/1K6/8/8 b - - 0 1
  8/8/1k6/8/8/8/2r5/1r3K2 w - - 0 1
  # pair 2 — stalemate / stalemate
  7k/5Q2/6K1/8/8/8/8/8 b - - 0 1
  8/8/8/8/8/6k1/5q2/7K w - - 0 1
  # pair 3 — checkmate / checkmate
  R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1
  6k1/8/8/8/8/8/5PPP/r5K1 w - - 0 1
  # pair 4 — stalemate / stalemate
  k7/1R6/2K5/8/8/8/8/8 b - - 0 1
  8/8/8/8/8/2k5/1r6/K7 w - - 0 1
  ```

- **Verified, not forced**: independent pair-wise reconstruction from the
  404-row draft (`0b6ca2eda1434ae802c23ac45e5ef29774ae167f21418edb24906eb0127ff28b`)
  produced byte-identical kept/dropped files. The resulting hashes match
  the reviewer's predictions exactly: current suite **396 rows / 198
  pairs**, SHA-256 `09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3`;
  removed rows **8 rows / 4 pairs**, SHA-256
  `57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e`.
  Independent checks found 0 duplicate normalized keys, 198/198 adjacent
  color-reversed pairs, all 396 rows valid, and every retained row has a
  legal move. Pinned-archive regeneration from BOTH `e50bf80f…` and the
  actual branch base `17665d23…` reproduced the same two files
  byte-for-byte.
- **Strict variants with BOTH filters**: no-src remains **206 rows / 103
  pairs**, SHA-256 `ef38ea356f62b735fe226b101f492db716ba6a9a885ef5542a4e3db6d022db77`;
  collections-only remains **172 rows / 86 pairs**, SHA-256
  `90e8ef133556c2e7806002f775d6cfa4f8a10e433919394b17f4a15c95a4e8c6`.
  The terminal filter dropped 0 pairs from either strict variant (all four
  removed pairs came from src/ test positions).
- **Provenance pin audit**: all 29 source content SHA-256 values match
  the full `e50bf80f…` archive. Three blob IDs had accidentally been
  recorded from a later moving `origin/main` and are corrected in the
  table below: `CORRECTIONS.md` -> `51c8c50ca74b5c8e78800598ca02732b8f30b539`,
  `PAPER_NOTES.md` -> `f1e72dbecc08ed352563378d7112c8c294ecaa83`, and
  `experiments.jsonl` -> `f43a45a140124d83415ee149f276533b3d39a7fc`.
  After correction, all 29 blob IDs and content hashes match the pinned
  archive exactly.
- **Stale-board fail-open fixed**: any `info string` line is fatal,
  including during position/go, because morue prints it on a rejected FEN
  and leaves the old board installed. Strict depth>=1 remains enforced;
  depth 0 and `bestmove 0000` are fatal. Synthetic regressions cover the
  info-string/stale-board path, a valid-depth info line followed by
  `bestmove 0000`, and depth 0 separately.
- **Success-only completion sentinel**: only a fully successful run
  appends `# G1-D6-COMPLETE rows=N suite_sha256=… engine_sha256=… depth=D`
  as the final line. The synthetic crash-on-second-search test leaves one
  partial data row, exits nonzero, and writes NO sentinel; success tests
  verify the final line's row count, suite SHA, engine SHA, and depth.
- **Pinned tooling version**: python-chess **distribution 1.999**, module
  `chess.__version__` **1.11.2** (verified with `importlib.metadata.version`
  and `chess.__version__`). Exact test invocation:

  ```sh
  ~/.local/bin/uv run --with python-chess==1.999 \
      python3 experiments/e7b/test_g1_tooling.py
  ```

  Result: **33 tests run, 32 passed + 1 expected environment skip**
  (`test_validate_pairs_requires_chess`, which skips when python-chess is
  available), `OK (skipped=1)`, no warnings/failures, and 0 lingering
  fake/tooling processes. These are synthetic/local tooling tests only:
  NO real engine, build, G1, R5, pookie, or fresh sampling was run.

### Suite artifact (current, validity + terminal filtered)
- Path: `experiments/e7b/g1_public_suite.fens`
- Lines: **396** = **198 colors-reversed adjacent pairs** (verified: 0
  duplicate normalized keys, 0 missing reverses, 198/198 adjacent pairs,
  0 invalid rows, and every row has at least one legal move).
- SHA-256: `09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3`
- Removed-terminal artifact: `experiments/e7b/g1_suite_terminal_rows.fens`,
  **8 lines = 4 pairs**, SHA-256
  `57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e`.
- Validation: pair-wise `chess.Board(fen).is_valid()` keeps an adjacent
  pair only when BOTH lines are valid, then `--exclude-terminal` drops a
  pair when either form has `not any(board.legal_moves)`. **python-chess
  distribution 1.999 / module 1.11.2**, suite-tooling dependency only via
  `~/.local/bin/uv run --with python-chess==1.999 python3`; the engine
  remains zero-dependency. 242 draft pairs -> 202 validity-kept / 40
  dropped (80 rows), then 202 -> 198 terminal-kept / 4 dropped (8 rows).
- Format: one canonical 6-field FEN per line (`board turn castling ep 0 1`);
  each base line immediately followed by its color-reversed line.
- Generator: `experiments/e7b/make_g1_public_suite.py` (stdlib-only apart
  from the optional validation import; deterministic — pinned-archive
  re-runs produced byte-identical output).
- Exact reproduction (source archive pinned to FULL commit
  `e50bf80f62a2617fcd12fcaa15c6248be823f2d5`, not a moving `origin/main`):

  ```sh
  cd /Users/thibaut/ws/morue-e7b-t1
  tree=$(mktemp -d /tmp/g1_main_tree.XXXXXX)
  git archive e50bf80f62a2617fcd12fcaa15c6248be823f2d5 | tar -x -C "$tree"
  ~/.local/bin/uv run --with python-chess==1.999 python3 \
      experiments/e7b/make_g1_public_suite.py --tree "$tree" \
      --validate-pairs --exclude-terminal \
      --rejected-out /tmp/g1_repro_rejected.fens \
      --terminal-out /tmp/g1_repro_terminal.fens \
      --out /tmp/g1_repro_suite.fens
  shasum -a 256 /tmp/g1_repro_suite.fens /tmp/g1_repro_terminal.fens
  ```

  Expected suite/terminal hashes are exactly the two SHA-256 values above;
  the rejected-rows artifact remains 80 rows at SHA-256
  `d3dedabe9d559225b22f3826dee88bd0ba1857e97a419c8a76a07f86a0308b73`.

### Normalization and reversal rules
- Normalized key = four fields `board turn castling ep`, halfmove/fullmove
  counters discarded, castling canonicalized to KQkq order — identical to
  FRESH_HOLDOUT_PROTOCOL.md label/position rule 4.
- Color reversal replicates the repo's `mirror_fen` (src/main.rs): ranks
  reversed + piece case swapped, side to move swapped, castling case
  swapped and re-canonicalized, en-passant rank r -> 9-r.
- Dedup by normalized key; final lines deduped by key. The pre-filter
  regex is deliberately loose about rank widths; the python-chess
  validation is the authoritative syntax+legality gate (it rejected the
  6 malformed rows above).

### Source-scope decision (disclosed ambiguity)
The >=300-line bar is unachievable from the established collection files
alone (93 unique keys -> 186 paired lines BEFORE validation) or from all
non-src public files (112 unique -> 224 paired lines BEFORE validation).
The suite therefore also includes the pre-existing public test/gate FENs
tracked in `src/main.rs` + `src/board/mod.rs` in the pinned archive
(perft gates, mate/stalemate oracles, eval/search pins). Rationale: (1)
the >=300 requirement is otherwise unmeetable from existing public
material; (2) the master's own panel tooling
(PANEL_EXCLUSION_SOURCES.md §2.2) classifies src test FENs and experiment
docs as public artifact material harvested from public worktrees; (3)
sources are taken only from archive
`e50bf80f62a2617fcd12fcaa15c6248be823f2d5`, so no candidate-PR-specific
FENs are included; (4) full per-source provenance below allows
one-command rebuild under any stricter rule. Strict deterministic
variants below are the VALIDATED counts (python-chess distribution
1.999/module 1.11.2 pair filter AND the no-legal-move terminal filter),
not the unvalidated 224/186 source-pool sizes:
- `--exclude-src` (all non-src public files): **206 lines** (103 pairs),
  sha256 `ef38ea356f62b735fe226b101f492db716ba6a9a885ef5542a4e3db6d022db77`;
  terminal filter dropped 0 pairs.
- `--collections-only` (established collection files only): **172 lines**
  (86 pairs), sha256 `90e8ef133556c2e7806002f775d6cfa4f8a10e433919394b17f4a15c95a4e8c6`;
  terminal filter dropped 0 pairs.
If the master rules that src/ test FENs are out of scope, regenerate with
the corresponding flag; the suite is replaced deterministically.

### Excluded from sources (master instruction: NO sealed heldout or fresh holdout)
`tools/panel_exclusions.fen`, `tools/panel_exclusions_manifest.json`,
`tools/make_panel_exclusions.py`, `tools/sample_fresh_holdout.py`,
`FRESH_HOLDOUT_PROTOCOL.md`, `PANEL_EXCLUSION_SOURCES.md`,
`tests/test_make_panel_exclusions.py`, `tests/test_sample_fresh_holdout.py`;
plus all files added by this candidate PR (`E7b-LOG.md`,
`E7B-T1-REVIEW-CHECKLIST.md`, `experiments/e7b/*`).

### Panel-disjointness audit (observation for A7 / open item O-15)
- Source-key level (250 unique keys before validation): 222 inside the
  pinned exclusion artifact v3; 28 outside (25 unique SEE pin-suite
  positions whose raw .fen/.tsv lines the v3 quoted-string harvest missed
  + 3 src/main.rs keys).
- Current validated+terminal-filtered suite level (396 unique keys): 181
  inside the artifact; only 16 keys have BOTH color forms inside; 215
  lines have keys outside the artifact. For audit continuity, the
  pre-terminal 404-row draft had 185 inside / 219 outside; the four
  removed pairs account for 4 inside + 4 outside keys, while the
  both-color-forms-inside count remains 16.
- Flagged for the master: the v3 harvest reads quoted/backticked/fenced
  strings, so raw `.fen` file lines (the SEE pin suite) were missed, and
  mirror forms are not harvested at all — color-reversed G1 lines are
  mostly NOT covered by the panel exclusion list. If G1 and the fresh
  panel must be disjoint in both color forms, the exclusion harvest needs
  raw-.fen-line and mirror-form coverage (candidate A7/O-15 item). No
  suite position was sourced from any sealed/fresh file; the artifact was
  used only for this overlap audit, never as a position source.

### Source provenance (pinned archive e50bf80f62a2617fcd12fcaa15c6248be823f2d5; unique-key counts are pre-validation source contributions)
Format per line: `<git blob sha>  <content sha256>  <unique keys>  <category>  <path>`
```
51c8c50ca74b5c8e78800598ca02732b8f30b539  47051e8476688f47320bcb81ebc26d162e2371c12266af2302603f4b171ef5f9    1  public root doc                        CORRECTIONS.md
d831c4dd7a4508ead52481b9b70998cac30da5cf  3bb15a21d3e6c723eee2428c998f220cdecd42ff20bacc4956807067bedc4ce8    2  public root doc                        EXPERIMENTS.md
f1e72dbecc08ed352563378d7112c8c294ecaa83  5f88aa0d4d0b4c1b850f1b48e0a2e44ffa92e6599efcfea958a7a5c172322e86    1  public root doc                        PAPER_NOTES.md
f43a45a140124d83415ee149f276533b3d39a7fc  a9d3643dfddadc53da23d997c8d8f34120681246d439d3efb363c96e51991b18    2  public root doc                        experiments.jsonl
f6fdfb2f9049d4d64c684192a5d8249403d6107b  f250ba634bf1fefcd864bb3f8c8e732c2c874a37a2d6fe9bdb13ea466ba439f8    6  public experiment log/doc              experiments/e3/e3a-lmr-implementer-log.md
1b9aa2c224f106654f803a65c9ab2bab30803504  2d8f45a22fe2b4e14f19ce5458c5120c121ac747e6f731522fe891f671e791d0    2  public experiment log/doc              experiments/e3/e3b-aspiration-implementer-log.md
f85751624088fdb49008b365ad213466d974f0b0  d3cde795c7092770523a0ca5e81371bcf2019b276ba6ed794e61e81a5d4c7723    1  public experiment log/doc              experiments/e3/e3b-aspiration-review.md
3c608c6ce74b70f9e0e7401cf35ce76bddb77dea  a3dd97cc5f70f94cd774a39d6a4295fb79b5d92e22702ffb94842db800dcf752    2  public experiment log/doc              experiments/e4/e4a-pvs-implementer-log.md
cda3741565e05cf0d2373a36c8dcf1e45fc0c2b6  3df452e5c5f0a8c460816bb7d7b58225fcf9bda13ea244da3d9e839f181e4693    4  public experiment log/doc              experiments/e4/e4a-pvs-review.md
0818eb13405b377c8d4a103acc6fb3ab91469ba3  e1f4768f0a1978e4519e5e6e0181e29d124da82639bc9f35dc76f45c136ef3b4    1  public experiment log/doc              experiments/e4/e4b-history-review.md
3367f561923598cc82316ed6b934d18447db36f7  c756ff99b3f1c4382845d57a767279f621856db0d797ff370547dc4ef977c5d8   27  gate collection file (SEE pin suite)   experiments/e4/e4c-pin-suite.fen
9b98ab5b23ad9d0d7e9fc51b58e9df38eb0e50dc  9b8c3574d475d04de9dc92ce34999b6de60fc570c40c175feed6745217c8d930   27  gate collection file (SEE pin suite)   experiments/e4/e4c-pin-suite.tsv
0a0410bec293ea95e324b673dd5bd9ff1f934432  3331e17d6140117f3c5e232c11e95ecfe4af85b8217ca67f265250f5c74f7ae9    2  public experiment log/doc              experiments/e4/e4c-see-review.md
e731b00acd6ef7b532d815692b06e61a7a2dd48a  edc9e92fe3dddd0a2e9335ca9a7a15eab84a32e88d62246c9f0db914547e39d2    3  public experiment log/doc              experiments/e4/e4d-futility-implementer-log.md
be6f13b847cc9c7f0d64125f43287ca6f816c567  3b6a2e444ef66e42f4605a33c5d3b873b99a60041d4218ec012800d221424939    1  public experiment log/doc              experiments/e4/e4d-futility-review.md
2f422cf8b3581fad6e5877379eb798c02e10b79d  8490868e1c9eca7ffb484356b837539dc6c25d639f2da50765751ca69c6434cf    2  public experiment log/doc              experiments/e4/e4e-makeunmake-review.md
c194f4d0592dff79f949687417dd900b14e46008  8e55ebe6e191799f82b3a80a65df5014f5d44400fe90a03b4f1b6a1c7fd0c06a    2  public experiment log/doc              experiments/e5/e2c-revival-log.md
7ddc2698c6fb9a31ad1c0da631fc1a9c3f263758  1db714437c792a1566764f2324ff833a7d71387dfcb306070486f670d0a94172    2  public experiment log/doc              experiments/e5/e5a-passedpawns-log.md
58debf4e784a873cde381b508d52b2f8fa4517e9  044f943396270e7244a02f0e6612c605b7bb5b80b04cad6ef4a053c77c57e7ba    1  public experiment log/doc              experiments/e5/e5a-passedpawns-review.md
36440816399036a17453e65ac379016cd34e3168  a780f37131091f1aadac2f43c2ae79a4360eae0c8201f228f4e076af3edc8d61    1  public experiment log/doc              experiments/e5/e5b-drawish-log.md
7bb4249b138789df85e0eadd41d7a3dcf1b6d349  6d01c464399248517f2a3d90247c2bab5b40fe3efa51fa2b92c66bd1ee81dc78    1  public experiment log/doc              experiments/e5/e5b-drawish-review.md
8cd4ba15af04052a9351f43f673c763c820a551c  54e318e08b6eb8ef85abcd78cd56251e8f06b3deb2983b14aafb4cc3a828ae77    2  public experiment log/doc              experiments/e5/e5c-mopup-log.md
5c61ff6cb10bfc1ae863909e726dfcc3699e9962  d842277cc777ef2674f12f354e7823f4d842e69b9ec55a0fa83311c71f550fa1    1  public experiment log/doc              experiments/icca-scout.md
cc3172b008bdb2db0ec4e13a564cc9ee5c2f2142  5344a0d872a41de97c9486d9600ec934a62ce674d87fb317a2c5cdebac8337b9    2  public experiment log/doc              experiments/scout3.md
6aef9f8647c1bd0cfd96a64724c3133890eab9d8  43e0447fe6a8fe7099cce065eade78fabe29f1ac9ca0e6211963739161d4a12f    1  public test/gate positions (src/)      src/board/mod.rs
8dc99fa603b869d32ca2f3424e062f6d5f8842aa  2b8a03247728612136b6b84f385747c4601bdcda6ed8a43e62a944795742c294  145  public test/gate positions (src/)      src/main.rs
9219988b421609604032709983f62b232d9a165f  5aae4e0fdd8f7cb0dadd9a6334072b189acf203e0262361bbdb9b53a1bcff205   52  endgame collection file                tools/endgame_suite.fen
41e57cbaf690f9ee9131d3318ecd53322f100ab2  874e08652e077c7ea6a233eb8affef932ebfe5e23f722153a5954f19a6801a97   14  endgame collection file                tools/make_endgame_suite.py
bd5660be971b4111b34984680e9b6b46a8857a4d  6193338d50e41446e9c4fae855fef158854d324d489630ad263e79b14cb161c3    7  bench collection file (incl. book exits) tools/search_eval.py
```
Total: 29 source files, 250 unique normalized source
keys, 396 current validated+terminal-filtered suite lines, suite sha256
`09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3`
(plus the separate 8-row terminal artifact at sha256 `57eb2f568509ae934e224f3438f0699e2f8f6c282e6c3993a6a7520100e2402e`).

### Exact G1 d6 command (PRE-COMMITTED, NOT RUN — requires new master token)
morue's UCI loop is asynchronous (src/uci.rs): a `position`/`ucinewgame`/
`quit` pipelined immediately after `go` aborts the search, so each search
must wait for its `bestmove`. The committed driver
`experiments/e7b/g1_run_d6.py` (stdlib-only; fixed in review rounds 2–3
and covered by the synthetic fake-UCI tests above) does exactly that and
writes a raw per-position log (fen, depth, score_kind, score, nodes,
bestmove, wall_s). Exact command, per binary (NOT RUN):

    python3 experiments/e7b/g1_run_d6.py --engine ./target/release/moruesec \
        --suite experiments/e7b/g1_public_suite.fens --depth 6 \
        --out /tmp/g1_candidate_d6.tsv
    python3 experiments/e7b/g1_run_d6.py \
        --engine /Users/thibaut/ws/morue-main-ref/moruesec \
        --suite experiments/e7b/g1_public_suite.fens --depth 6 \
        --out /tmp/g1_reference_d6.tsv

Metrics computed from the two raw logs per the pre-committed G1 bars: mean
signed and mean absolute cp delta (candidate − reference; mate scores
compared as mates), count |delta| > 50 cp, bestmove flips on |ref| >= 300 cp
FENs (must be 0), mates preserved, |mean signed delta| <= 5 cp, and nps
regression <= 3% (nps = nodes / wall_s per search; the engine does not
print nps). Searches may complete below d6 on mate positions with legal
moves; the raw log records the actual depth, but depth 0 is rejected and
no-legal-move terminal pairs are absent from the suite. Any `info
string`, missing/malformed result, or process error exits the driver
nonzero. Each log is comparable ONLY if its final
`# G1-D6-COMPLETE rows=396 suite_sha256=09192fc20e12442fc18a5bc6e1b04cab77c96b052479cf8251713451ee4bace3 engine_sha256=… depth=6`
sentinel is present and its row count/suite SHA/depth match; the engine
SHA is checked against the respective candidate/reference binary. A
partial or crashed run has no success sentinel and must not be compared.
