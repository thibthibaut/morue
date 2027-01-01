# BASELINE E8 — loss-driven heuristic batch (pre-registration, rev 5)

Date: 2027-01-01. Reference base: origin/main @ 4546630. Idea source:
`ANALYSIS.md` + `analysis/` + `games/` (PR #11) — 24-game morue vs SF19
loss study with per-loss critical-ply analysis and a 230-position static
eval comparison. **Rev 5** = master priority correction to rev 4: card
order now follows research-eval's order exactly —
**1) Card A king ray/battery, 2) Card C trade-down (simplest, promoted,
math-paraphrased with draw guards), 3) threat matrix, 4) optional Card B
targeting-only or skip, 5) E8-c′ last.** Rev 4 had Card B second and
Card C fourth; those sections are flipped here. Rev history: rev 2 =
E5-a2/a3 failures + scout de-dup; rev 3 = depth-8 anomaly NOT REPRODUCED
(blocker removed, watch note kept); rev 4 = research-eval amended review
(gene de-dup, threat matrix added, trade-down promoted, fresh-holdout
gate); rev 5 = this priority correction. No engine evaluation has been
run for any revision.

**Naming caution:** E8 cards implement ANALYSIS.md hypotheses
(loss-driven, 2027-01-01), not E1's rejected H1/H2/H3 genes.

**Acceptance rule (fixed, all cards):** H1-style rule (BASELINE_E3.md §3)
+ canonical panel (METRICS.md) + E5-style static bands (full dev within
+0.5%, no bucket regresses >+2%) + A6 (sealed heldout primary for tuned
weights; winrate gate + fixed-depth A/B before merge) + the FRESH
HOLDOUT requirement below. Screens by main agent on pookie; implementers
local only.

---

## P0 — watch note (rev 3 status, kept unchanged through rev 5)

The depth-8 no-bestmove observation is **NOT REPRODUCED** (master,
2027-01-01, same binary sha256 `ddb9027f…e89f1c` = this benchmark's
recorded `morue_sha256`; raw UCI both `go` variants → `bestmove b3c4`,
−20cp, 6,368,503 nodes; current `tools/loss_bench.py` passed twice
deterministically). Reclassified as a suspected original harness-or-load
artifact; the old driver preserved neither returncode nor stderr.
Stack-overflow hypothesis withdrawn as unconfirmed; **no stack fix is
asserted as needed; E8 strength screens are not blocked.** Watch note
kept: re-open only on recurrence with returncode/stderr evidence
(driver now records `morue_error`, `morue_stderr_tail`,
`morue_returncode`). Full record + reproduction artifacts with hashes:
`analysis/bench/ANOMALIES.md` rev 3 and `analysis/bench/repro/`.

---

## FRESH PRE-REGISTERED HOLDOUT — required before ANY E8 engine evaluation

PR #12 / amendment A7 (`HELDOUT_PANEL_2027-01-01.md`, branch
`master-hl`) pre-registers the one-shot sealed-holdout panel with a
**fixed candidate set** — main-reference, e2c-revival, e6b-v2b,
e6b2-pair29, e7-t2-only, e7-combo — and states: *"No other branch, gene,
or variant is admitted to this panel"* and *"no new variant may be
evaluated on this same sealed holdout. Any eval-changing follow-up …
requires a freshly sampled, pre-registered holdout from previously
unused lichess data before implementation/tuning."*

**E8 is not among the admitted candidates. Therefore, before ANY E8
engine evaluation (static MAE screen, search MAE, or winrate gate):**

1. Draw a **FRESH holdout sample** from previously unused lichess data
   (new reservoir seed per EXPERIMENTS.md split discipline; never
   inspected during tuning).
2. **Pre-register it before measurement**: fix the sample seed + md5,
   verify zero dev/heldout FEN overlap (count only, never rows), fix
   candidate commit hashes + binary hashes, and fix decision rules now —
   the PR #12 / A7 panel pattern (`HELDOUT_PANEL_2027-01-01.md`).
3. Only then run E8 screens against it. No gene shopping on any
   holdout; failing a target or guard means REJECT/PARK for that exact
   hash.

---

## Batch rules (rev 5)

- Each card on its OWN branch from origin/main @ 4546630; do NOT combine
  cards in one branch; one variant per gap per branch (de-dup vs scout
  rounds 2–3).
- **Sealed holdouts stay sealed** — the PR #12/A7 panel admits only its
  fixed candidates; E8 uses the FRESH holdout above, never the A7 panel
  and never the tuning dev sample for final numbers.
- Eval hot path stays allocation-free (origin/main eb29114 philosophy):
  stack-only, no new dynamic allocation in `evaluate()`; use
  `first_piece_on_ray`-style ray walks, never heap-allocating
  `attackers_to` (per `experiments/scout3-cards.md`).
- Win-flip protection mandatory (E5-b lesson): no term may flatten a
  genuine win; every card carries explicit win-preservation pins.
- Logs to `<worktree>/E8-LOG.md`; exact pin values measured and recorded
  in the log BEFORE screening (E5-a-log practice); panel rows appended
  to `experiments/metrics.csv` in the merge commit.
- Diagnostics use `tools/loss_bench.py` (this PR): fixed-depth,
  fresh-process-per-search, contention-immune; dev diagnostic only.
- Research-search re-read (still operative): §11 check extensions /
  qsearch quiet checks are net-negative and node-explosive — excluded
  from E8; §15 search-efficiency top-8 invalidated by E3 NO-MERGE
  verdicts — E8 stays eval-focused.

## Closed lines — do not repeat (refreshed rev 4, unchanged in rev 5)

- **Pawn shield** — E2-b (missing=30, advanced=5, phase-tapered):
  target FAIL (215.8 vs ≤211.0, sim-proven unreachable), reverted per
  rule (EXPERIMENTS.md E2 table; experiments.jsonl E2-b). → removed
  from Card A.
- **Flat rook open/semi-open file** — E2-d (+25/+15): target FAIL
  (216.0 vs ≤211.0; global min 214.5), reverted (experiments.jsonl
  E2-d). → removed from Card B.
- **Rook on 7th rank** — E7-T1 (+20mg/+40eg, Fruit): REVERT, "no gene
  helps" (origin/e7 `E7-LOG.md` §T1). → removed from Card B.
- **Enemy-piece proximity to king (tropism)** — E7-T3 king tropism
  light (own N/B/R/Q near ENEMY king, Chebyshev 1–3, Q6/R3/N2/B2 ×
  (4−d), cap 24cp, mg-only): KEPT at 2× gene but on HOLD (PR #8);
  the former "enemy Q within Chebyshev 2 of own king" overlapped it →
  removed from Card A.
- **Positive passed-pawn bonuses** — E5-a (pookie fail), **E5-a2**
  (full dev 140.1 = +1.1%, equal +2.05%, endgame 160.0 = +1.0%) and
  **E5-a3** (142.0 = +2.5%, equal +4.5%, endgame 165.2 = +4.3%) both
  FAIL all three pre-registered criteria (PR #15 local screen,
  n=46,553; log `experiments/e5/e5a-variants-local-screen-log.md`).
  4th independent negative after E1-H2 → line closed.
- **Blocked-passer zeroing** — offline simulation of e5-a2 with blocked
  passers zeroed reaches only endgame +0.36..+0.82 and full
  139.35..139.61 — still outside target (PR #15). Blocked-passer
  positions carry 40/78/67% of the e5-a/a2/a3 endgame regression, but
  zeroing them does not recover it.
- **Blockade-aware passer tables** — scout2 idea #3 / scout3 Card 3:
  deprioritized with the passer line.
- E1 tapered king / passed pawn / bishop pair (REJECT 2026-12-31);
  E3 LMR + aspiration (NO-MERGE, combined n=240/arm dead neutral);
  E5-b OCB win guard (refuted); scout3 Card 1 safe-check split and
  Card 8 king-passer proximity (DEFERRED as duplicative,
  `experiments/scout3-cards.md`); scout3 Card 7 blocked-position
  flood-fill (REJECTED: excessive complexity / heap allocation).
- Check extensions / qsearch quiet checks (research-search §11:
  net-negative, node-explosive).

---

## Card A — King ray/battery ONLY (was E8-a) — Priority 1

**Scope (rev 4, unchanged in rev 5):** pawn-shield gene REMOVED (E2-b
duplicate, failed); enemy-Q-within-Chebyshev-2 REMOVED (E7-T3 tropism
overlap). What remains is king-centric **ray/battery** penalties only —
mechanistically distinct from E2-d's rook-centric flat file bonuses
(those rewarded the rook's file; these penalize the *king's* exposure).

**Evidence:** game 0 `rnbq1rk1/pp2bppp/8/3pQ3/P7/1N6/1PP2PPP/R1B1KB1R w KQ - 4 7`
(Ke1 uncastled, queens on): morue static 0 vs SF −64; c4?? opened lines
toward the king → −744 (swing 673cp); later −150 vs SF −837 on
`3b1r1k/5q1P/2Qp2r1/3Pp3/8/P5p1/2P4R/1K5R w - - 0 29` (morue's king
PST rewards Kb1 +30). Game 4 `2r4r/pp1b3p/3Qp3/1k1p2P1/3PN2b/3q4/P4P1P/R4RK1 w - - 7 5`
(black Kb5): morue −285 vs SF +286. loss_bench: morue c2c4/f1d3 at
d4–d8 vs SF e5h5/f1e2 — depth does not fix it.

**Proposed change (small):** `king_ray_danger(board)` in `src/eval.rs`,
king-centric ray walks only (allocation-free, `first_piece_on_ray`
pattern per `experiments/scout3-cards.md` Card A):
1. **Center ray:** uncastled king on d/e file with an enemy R/Q on the
   same open file with a clear ray to the king → large penalty
   (rookie `CENTER_RAY` −70mg/−10eg class); semi-open variant smaller
   (`CENTER_SEMI_RAY` −35/−5 class).
2. **Ray battery:** enemy R/Q on an open file directly facing the king
   (any file) → penalty (`RAY_BATTERY` −90/−15 class); adjacent file →
   smaller (`FLANK_BATTERY` −30/−5 class).
3. Phase gate (full in MG, tapered toward 0 in EG — rookie gates on
   phase < 0.80–0.85; morue equivalent: taper by `game_phase` against
   `KING_TAPER_CAP`), per-side cap, color-symmetric, stack-only.
   Weights: published rookie flat per-file values as starting pins (see
   `experiments/scout3-cards.md` Card A table); do **not** copy
   zathras/Eden's exponential `−30 * 2^openFiles` (explicitly rejected
   there as dominating).

**Target bucket:** dev slice "rayed king" (queens on AND enemy R/Q with
a clear file ray to either king). Target: **slice static MAE −3%+**;
full dev within +0.5%; no piece-count bucket regresses >+2%.

**Guards:** mirror-symmetry tests with card FENs; startpos unchanged;
turn-independence; oracle suite unchanged; clippy clean; zero-alloc;
win-flip pins (mate-in-1 FENs keep mate-dominant scores); per-side cap
unit-tested; kingless-FEN guard.

**Falsification:** REJECT/revert if slice MAE improves <3%, full dev
regresses >+0.5%, any bucket >+2%, slow-loop gate @200ms significant
regression (z p<0.05 at 1800/2500/pooled), fresh-holdout spot-check
regresses, or any guard fails. Diagnostic (not a gate): game-0 FEN
static 0 → negative and game-4 FEN static −285 → positive, each by
≥100cp toward SF; fixed-depth moves shift away from c2c4 / d6d7.

**Prior art / de-dup:** E2-b pawn shield FAILED (removed); E7-T3
tropism HOLD (removed); icca-scout notes E2-b's documented follow-up
(condition shield on enemy R/Q on file) remains open — Card A's
king-centric ray framing is the rev-4 vehicle for that open follow-up;
scout3 Card 2 / 6f8b421 Card A is the implementation-ready source.

---

## Card C — Trade-down bonus, PROMOTED (was optional) — Priority 2 (rev 5: raised from #4 per master correction; simplest card)

**Rev 4 promotion, rev 5 re-prioritization:** moved from "optional,
master to pre-register" (rev 3) to carded at #4 (rev 4), now **#2 per
master's research-eval order correction** — simplest card, directly
targets game 2's conversion failure (scout3's own suggested first
card). **Math paraphrased** (AGPL ideas-only: mechanism described in
original words, not zathras's exact formula) and **draw-signature
guards** added (E5-c lesson: material gates fired on dead draws).

**Evidence:** game 2 — morue failed to convert (Rc5?? vs Rc4! trade
sequence; scout3 gap (c) endgame conversion); game 11 material
overvaluation (+124cp); top disagreement −734cp where morue counts
material at face value while pieces are uncoordinated
(`rr3bk1/5p1p/6p1/n2qp3/2P1P3/4B3/P1N3PP/1R3R1K w - - 0 6`, morue −755
vs SF −21).

**Proposed change (small, math paraphrased):** `trade_down_bonus(board)`
in `src/eval.rs` — when one side is ahead by more than roughly a pawn
AND total material on the board is low, award the leading side a bonus
that **grows as the remaining material shrinks** (monotone decreasing in
total material, roughly linear, reaching on the order of +60..+70cp near
bare-material endgames and ~0 at full material), so the eval prefers
trades when converting an advantage. Exact constants are starting pins
to be fixed in E8-LOG before screening (paraphrased from the Eden
trade-down mechanism, zathras PR #183 via `experiments/scout3.md`
Card 5 / `experiments/scout3-cards.md` Card C — formula deliberately
not copied). Phase-gated to endgames; color-symmetric; stack-only.

**Draw-signature guards (mandatory):** the bonus must NOT fire on draw
signatures — (a) insufficient mating material (KBvK, KNvK, KBBvK
same-color, KNNvK, wrong-color bishop + rook pawn vs bare king — the
E5-c dead-draw cohort); (b) fully blocked pawn structures with no legal
pawn advance for either side (blockage signature, research-eval §1.19 —
cheap per-pawn front-square occupancy check, NOT the rejected
flood-fill); (c) bonus capped so it can never exceed the side's
material advantage class. Unit tests pinning each guard.

**Target bucket:** dev slice "winning endgame" (side ahead ≥100cp
class AND <10 pieces). Target: **slice static MAE −3%+**; bands as
Card A.

**Guards:** mirror symmetry; startpos unchanged (not ahead, full
material); turn-independence; oracle suite unchanged; clippy clean;
zero-alloc; the three draw-signature guards above unit-tested with
dead-draw FENs; win-flip pins (genuine wins keep mate-dominant scores).

**Falsification:** same rule shape as Card A; **auto-revert if any
draw-signature guard test fails** (E5-c lesson). Diagnostic (not a
gate): on game-2-like winning endgame FENs the static eval of
post-trade positions rises relative to pre-trade positions vs the
reference binary.

---

## Card T — Threat matrix (research-eval §1.20) — Priority 3

**Source:** `experiments/e4/e4-research-eval.md` §1.20 — SF-classic
`ThreatenedByPawnPenalty` (N/B S(56,70), R S(76,99), Q S(86,118) —
mg/eg tapered pairs) and the `ThreatBonus[attacker][victim]` table
(e.g. knight attacks queen S(41,100)). Mechanism paraphrased: when a
piece attacks a **more valuable** enemy piece that is **undefended or
out-attacked** (attacked more times than defended), award a bonus
indexed by (attacker kind, victim kind); separately, penalize own
N/B/R/Q that are attacked by an enemy pawn (hanging-piece awareness).

**Evidence links (loss-driven):** game 4 — morue missed the Rab1 queen
trap (a hanging-queen threat pattern; morue static −285 vs SF +286);
game 11 — morue's Nf4?? allowed Rg4 tempo on the knight (loss_bench d8
SF PV: …Rg4); game 0 cluster — Q+R+g3 storm vs Kb1 (morue −150 vs SF
−837). Bucket rationale: the **decisive** bucket is morue's weakest
(dev_mae_decisive ≈ 402cp in E2/E7 logs vs 138cp full) — hanging-piece
and threat patterns dominate decisive positions.

**Proposed change (small):** `threat_matrix_score(board)` in
`src/eval.rs` — fixed 6×6 (kind×kind) stack table, no allocation;
attack detection via allocation-free ray walks / fixed-offset knight
and pawn tables (never `attackers_to`); bonus only when victim is more
valuable AND (undefended OR attackers > defenders); threatened-by-pawn
penalty per kind; mg/eg tapered pairs (S(mg,eg) convention) using the
research-eval §1.20 SF-classic values as **starting pins**; per-side
cap; color-symmetric under color swap.

**Target bucket:** dev slice "decisive" (|label| ≥ 300cp class, per the
existing bucket definitions) or "hanging piece present" (≥1 undefended
piece attacked by a more valuable enemy piece). Target: **slice static
MAE −3%+**; bands as Card A.

**Guards:** mirror-symmetry tests (table symmetric under color swap);
startpos unchanged (no hanging pieces at start — pin exact 0);
turn-independence; oracle suite unchanged; clippy clean; zero-alloc
(fixed stack table); win-flip pins; per-side cap unit-tested; never
double-count a pair already resolved by search (keep weights modest —
static term, search decides tactics).

**Falsification:** same rule shape as Card A. Diagnostic (not a gate):
on the game-11 FEN the static eval of the position after Nf4 (knight
attacked along the g-file) drops relative to reference; on game-4 FEN
the static moves toward SF's +286 by ≥100cp.

---

## Card B — Rook targeting ONLY, enemy K/Q on file (was E8-b) — Priority 4, OPTIONAL or skip (rev 5: lowered from #2 per master correction)

**Scope (rev 4, unchanged in rev 5):** flat open-file (+25) / semi-open
(+12) REMOVED (E2-d duplicate, failed); +20 7th-rank REMOVED (E7-T1
duplicate, reverted); behind-own-passer +15 REMOVED (passer-line
adjacent, scout3 Card 3 deprioritized). What remains is **targeting
only**: a rook on an open file **where the enemy king or queen sits on
that file**.

**Evidence:** game 2 `6k1/2B5/3P1n2/6bp/1r2pp2/7P/P1RN2PK/8 w - - 5 24`
— static evals agree (+101 vs +85) yet morue chose passive Rc5 over
Rc4! (swing 201cp at d18); loss_bench: morue c2c5 at d4/d6 (c7a5 at
d8) vs SF c2c4 at all depths. Game 11 `r5k1/ppp3b1/6R1/3n4/3P4/8/PP3PPP/5RK1 b - - 0 3`:
morue +160 vs SF +36; loss_bench: morue d5f4 at d4–d8 vs SF a8d8/g8f7
(SF's d8 PV shows …Rg4 hitting the knight — a targeting pattern).

**Proposed change (small):** `rook_targeting(board)` in `src/eval.rs` —
per rook on an open file (no pawns of either color on the file): if the
**enemy king** is on that file → bonus (RIP `attacks-king` +30 class);
if the **enemy queen** is on that file → bonus (RIP `attacks-queen`
+27 class); both → larger, capped. King-centric ray walk
(allocation-free). Per-side cap; color-symmetric; stack-only;
phase-tapered (full MG, reduced EG). Weights: published RIP/rookie
values as starting pins (see `experiments/scout3.md` Card 4).

**Skip option:** master may **skip Card B entirely** — the flat
positional rook genes are closed (E2-d/E7-T1) and the targeting variant
is untested in morue; if skipped, game-2 conversion is addressed by
Card C (trade-down, now priority 2) instead.

**Target bucket (if run):** dev slice "rook targeting" (≥1 rook on an
open file bearing on the enemy K or Q). Target: **slice static MAE
−3%+**; bands as Card A.

**Guards:** mirror tests (edge files a/h, blocked files, K vs Q on
file); startpos unchanged (no open files at start); oracle suite
unchanged; clippy clean; zero-alloc; win-flip pins; per-side cap
unit-tested; never fires when the rook itself is en prise to a lesser
piece (E5-b-style protection).

**Falsification:** same rule shape as Card A. Diagnostic (not a gate):
on the game-2 FEN the static gap between Rc4 and Rc5 positions opens in
SF's direction; on game-11 FEN the +160 vs +36 gap narrows by ≥50cp.

**Prior art / de-dup:** E2-d flat open/semi FAILED (removed); E7-T1
rook-7th REVERTED (removed); scout3 Card 4 / 6f8b421 Card B is the
implementation-ready source for the targeting variant.

---

## E8-c′ — Exposed advanced-pawn penalty (rev 2 rewrite, unchanged) — Priority 5, LAST, low confidence

**Status:** penalty-only, distinct detector (undefended advanced pawn
attacked by enemy major/pawn, or enemy-pawn-controlled advance square;
race-math win-flip exclusion; never touches passer bonuses). Closed
lines it avoids: positive passer bonuses (E5-a/a2/a3), blocked-passer
zeroing (offline miss), blockade tables, E2-c doubled/isolated.
**Evidence is thin** (game 6 h5??, swing 118cp; SF itself liked h5 at
d4) — **auto-withdraw if the dev slice has <200 qualifying positions**,
or master may withdraw outright. Full card text unchanged from rev 2
(see git history of this file); anchors: game-6 FEN static +75 vs SF
+49; loss_bench d4 morue h4h5 +25 vs SF h4h5 +225.

**Falsification:** same rule shape; auto-withdraw on thin slice or any
guard failure.

---

## Revised E8 priorities (rev 5, summary — research-eval order per master correction)

1. **Card A — king ray/battery only** (pawn-shield and enemy-Q-proximity
   genes removed as E2-b/E7-T3 duplicates). Highest expected value
   (300–690cp errors, 2 of 5 losses).
2. **Card C — trade-down** (simplest card; promoted; math paraphrased
   with mandatory draw-signature guards). Directly targets game 2's
   conversion failure.
3. **Card T — threat matrix** (research-eval §1.20; targets the weakest
   bucket, decisive ≈402cp MAE).
4. **Card B — rook targeting only, enemy K/Q on file — OPTIONAL or
   skip** (flat open-file/7th-rank genes removed as E2-d/E7-T1
   duplicates).
5. **E8-c′ exposed advanced-pawn penalty — LAST**, auto-withdraw on
   thin slice or master discretion.
6. **P0 watch note (not a priority, not a blocker):** depth-8 anomaly
   NOT REPRODUCED (rev 3); re-open only on recurrence with
   returncode/stderr evidence.
7. **Protocol gate before any engine evaluation:** FRESH pre-registered
   holdout required (PR #12/A7 does not admit E8) — see section above.
8. **Closed — do not repeat:** see refreshed closed-lines list above.
