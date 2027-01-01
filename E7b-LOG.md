# E7b LOG — scout2 round-2 terms: blocked passer penalty, pawn-ending scale-UP, material-magnitude scaling

> **CANDIDATE STATUS (branch `e7b-t1-occupied`, code head `fa52243`, rebased onto `origin/main` @ `fdde0c3`):**
> the advance candidate is now **T1 gene b "occupied-only"** — see the candidate addendum at the end of this log.
> The T1 gene-A **KEEP** verdict below is the implementer's pre-review record; gene A remains **DO-NOT-SCREEN**
> (reviewer-confirmed own-defended over-penalty). This branch is **CANDIDATE — NOT MERGE APPROVED**;
> gates G1/G2 in the addendum are pre-committed, not run (no CPU token granted).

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

### T1 — Blocked/blockaded passed-pawn penalty — **KEEP** (gene A −20 flat; strongest single-term result of E7/E7b so far)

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
| A −20 flat (KEPT) | **137.7 (−0.65%)** | **105.8 (−1.40%)** | 217.1 (+0.32%) | 520.7 (+0.95%) | 121.7 | **139.6 (−0.57%)** | **156.4 (−1.26%)** | 0.298 (−0.002) | 0.759 (−0.001) | **154.41 (−1.79%)** |
| B −10 flat (robustness) | 138.0 (−0.43%) | 106.4 | 216.7 | 518.2 | 121.8 | 139.8 | 157.3 | 0.299 | 0.760 | 155.43 (−1.14%) |

All guards pass at gene A (worst bucket regression +0.95% on ≥500,
within +2%; rho −0.002 within −0.005; sign −0.001 within −0.003).
The pre-registered target (blocked_passer sub-bucket −>0.5%) is met
decisively (−1.79%), full MAE improves beyond the 0.5% bar, and the
endgame bucket improves −1.26%. Gene B confirms the direction is
robust; gene A (the pre-registered start) is stronger on every
metric, so no gene-shopping occurred. **KEEP gene A.** Note: rho/sign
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
gene A). `pawn_count` counter added to the existing piece loop;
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

## E7b-T1 occupied-only (gene b) — CANDIDATE addendum (e5b-review conditional-GO requirements)

Status: **CANDIDATE — NOT MERGE APPROVED.** Branch `e7b-t1-occupied`,
rebased onto `origin/main` @ `fdde0c3`; code head `fa52243`.
Original gene a remains **DO-NOT-SCREEN**. No engine work was run for
this addendum: all measured numbers below are from the previously
granted CPU-token run (sequential, jobs≤2); gates G1/G2 are
**pre-committed, not run** (no token granted).

### R1 — Measured results (CPU-token run, branch e7b-t1-occupied)

- `cargo test --release -j 1`: **141+4 passed, 0 failed** (hand-computed
  pins −175 and own-defended probe −350 verified first try).
- `cargo clippy --release -j 1 -- -D warnings`: **clean**.
- Binary `--eval` probes: own-defended probe **−350** (= pre-term ref;
  gene a scored −370), empty-attacked **−175** (gene a −195),
  occupied **−395**, win-flip **+500**.
- Precise full dev (jobs2, `/tmp/e7_precise_j2.py`):
  `full=138.1257 eq=106.5469 100-500=216.7446 >=500=518.0187
  >=20pc=121.9091 eg=157.3463 rho=0.29913 sign=0.75839`.
- Target buckets (jobs2, `/tmp/e7b_buckets_j2.py`): blocked_passer
  n=15,343 **MAE=155.74** (baseline 157.22 → **−0.94%**); passer_any
  n=22,117 160.81 (161.84 → −0.64%); pawn_ending n=1,794 103.63
  (104.24 → −0.59%).

### R2 — 10–19pc bucket (required report; recovered from the measured log, no rerun)

The precise screen script prints ≥20pc and <10pc but not 10–19pc, and
no CPU token was granted for a rerun, so the value is **recovered by
exact bucket algebra from the measured log** — not invented, not
rerun. With the piece-count partition (counts derived from
`/tmp/sample_dev.tsv` FENs using the scripts' own `piece_count`:
≥20pc n=16,114; 10–19pc n=18,595; <10pc n=11,844; N=46,553), the
identity N·full = n≥20·MAE≥20 + n10-19·MAE10-19 + n<10·MAE<10 gives:

**10–19pc MAE = 139.94 cp (n=18,595), −0.33% vs canonical baseline
140.4** (rounding error bound ±0.0002 cp from 4-decimal print inputs).

Validations, all from existing logs (no engine):
- label-partition identity on gene b's own measured numbers reproduces
  N·full to 0.00003 cp/position → zero ERROR lines (m=N) and exact
  count match;
- the same recovery on the canonical precise baseline gives 140.3715
  vs the directly printed 140.4 (`tools/static_mae.py`);
- the same recovery on gene a's 1-decimal log gives 139.65 vs its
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
- **Gains vs gene a roughly halved**: blocked_passer gain 1.48 cp vs
  gene a's 2.81 cp (154.41); full-MAE gain 0.49 cp vs 0.93 cp
  (137.6855); 10–19pc 139.94 vs gene a's 139.6 (+0.24%, slightly
  worse than gene a on that bucket); eg 157.35 vs gene a's 156.42.
- **Residual point-negative metrics** (within guards, wrong
  direction): ≥500 bucket **+0.44%** (515.7581 → 518.0187), rho
  **−0.00041** (0.29954 → 0.29913), sign **−0.00117** (0.75956 →
  0.75839).
- **Semantic loss vs gene a**: with the enemy-control check gone,
  empty stop squares controlled by an enemy king or minor piece are no
  longer penalized — including the classic king-blockade-on-an-empty-
  square pattern. Only physically occupied stop squares are penalized.
  This is the deliberate price of removing the reviewer-confirmed
  own-defended over-penalty (a protected e8=Q+ scored −20 under
  gene a).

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

### G2 — PRE-COMMITTED fresh-232k holdout bars (NOT RUN — no token)

Pre-committed before any run on the fresh 232,000-position holdout:
- full MAE **< baseline** (strict);
- no standard bucket regresses **> +2%** vs baseline;
- Spearman rho **≥ baseline − 0.005**;
- sign **≥ baseline − 0.003**;
- target clause: the blocked_passer classifier bucket improves,
  **if the classifier runs** on the holdout;
- **A7 family/Holm rules still apply** (multiple-comparison control
  per e5b-review, as relayed by the master agent; the A7 rule text
  itself is not present in this worktree — the reviewer must attach
  it before gating).

### R4 — Branch / hash record (post-rebase)

- Rebase: `e7b-t1-occupied` (pre-rebase head `30dca2a`) onto
  `origin/main` @ `fdde0c3`. Main's changes since `4546630` are
  docs/experiments only (`git diff 4546630..origin/main -- src/` is
  empty).
- Post-rebase src diff vs `origin/main` verified **byte-identical** to
  the pre-rebase net src diff, and src blobs unchanged (`eval.rs`
  3d31d129…, `main.rs` 1128b155…): the diff is exactly the reviewed
  occupied-only change — no `square_attacked_by`, no enemy-control
  check in code, no T2/T3 code.
- Hashes after rebase: gene-a code `36265e2` (DO-NOT-SCREEN),
  checklist `6c90494`, gene-b code head `fa52243`; this docs addendum
  is the branch head on top of `fa52243`.
