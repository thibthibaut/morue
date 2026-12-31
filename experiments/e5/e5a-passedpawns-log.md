# E5-a LOG — Passed pawns (tapered + king interaction + unstoppable)

- Date: 2026-12-31 (local, Apple Silicon; NO pookie/ssh use)
- Worktree: `/Users/thibaut/ws/morue-e5a`, branch `e5-a`, base `3c102ad`
  (= main pre-E5, same commit as BASELINE_E5.md reference)
- Diff left UNCOMMITTED (rule 2): `src/eval.rs` +183/−17,
  `src/main.rs` +250/−18, plus this new untracked `E5-LOG.md`
- Pre-registered target (BASELINE_E5.md, FIXED): endgame-bucket (<10
  pieces) static MAE −3% or more; full dev MAE within +0.5%; equal
  bucket no regression >+2%. **The MAE screen runs LATER on pookie by
  the main agent — it is PENDING and no local result below substitutes
  for it.**
- Idea source: `experiments/e4/e4-research-eval.md` §1.2/§1.16
  (Fruit mg +10..70 / eg +20..140 by rank; MadChess eg
  4/18/42/75/118/170; unstoppable +700..800; king-distance interaction).

## 1. What was implemented (src/eval.rs)

A passed pawn = no enemy pawn on the same or an adjacent file on any
rank ahead, AND no own pawn ahead on the same file (the back twin of a
doubled pair can never advance — the E4 survey's classic pitfall).
Scoring, from the passer's perspective, negated for Black:

1. **Rank bonus, tapered** — `PASSED_PAWN_MG`/`PASSED_PAWN_EG` indexed
   by relative rank (0 = home rank .. 5 = one step from promotion),
   interpolated by the existing phase plumbing. The king-taper
   interpolation was generalized into `tapered_value(mg, eg, phase)`
   (identical arithmetic, king tests still pin it) and the cap was
   renamed `KING_TAPER_CAP` → `PHASE_TAPER_CAP` since it is now shared.
2. **Enemy-king-distance gene** — the rank bonus is scaled by
   `PASSED_KING_DISTANCE_PCT = [0,25,50,75,100,100,100,100]` % by the
   defending king's Chebyshev distance to the promotion square
   (closer defending king = less valuable).
3. **Unstoppable / rule-of-the-square gene** — flat
   `UNSTOPPABLE_PASSER_BONUS = 800` (Fruit) when ALL of: the defender
   has no non-pawn material (`board.has_non_pawn_material`, reuses the
   null-move guard); every square ahead on the file up to promotion is
   empty; and `min(5, pawn_steps) + 1 < king_steps` — the wiki rule of
   the square in its conservative **defender-moves-first** reading, so
   the eval stays independent of the side to move (pinned property,
   see §4).

Deliberate simplifications (documented, pinned by tests):
- A passer blocked by a piece (enemy or own) on the square ahead is
  still *passed* (the definition is pawn-based) and keeps the rank
  bonus; the block only forbids the unstoppable bonus. No
  stop-square-control gene (not pre-registered).
- No own-king-support term (not in the pre-registered gene list).
- Kingless FENs: no distance scaling, no unstoppable bonus.

### Difference from the rejected E1-H2 (required reading)

H2 was a FLAT rank table `[0,0,5,10,20,35,60,0]` — no phase taper, no
king interaction, no unstoppable term — and an exhaustive 120k-table
search found no per-rank table passing the criteria (residuals flip
sign by subset; the existing PAWN_TABLE already prices advancement).
This variant is meaningfully different on every axis H2 lacked:
tapered mg/eg tables (endgame-weighted, where the <10-piece bucket
lives), defending-king-distance scaling, and the unstoppable bonus
gated on defender material + clear path + conservative race math.
Gene C below uses H2's own table as its middlegame form, isolating
what the new interactions add over H2.

## 2. Gene sweep (local, depth-6 bench vs reference)

Reference = `/Users/thibaut/ws/morue-main-ref/moruesec` (main
`3c102ad`). Protocol: `tools/search_eval.py bench --depth 6`. The
worktree's unmodified build matched the reference byte-exactly
(scores, nodes, bestmoves) before the edit.

Genes (mg/eg by relative rank 0..5; king-distance % and unstoppable
+800 fixed across all):

| gene | mg | eg | source |
|---|---|---|---|
| A "fruit-mid" (LEFT IN THE DIFF) | 10,15,25,40,55,70 | 20,35,55,80,110,140 | inside Fruit ranges |
| B "madchess" | 2,8,20,35,60,85 | 4,18,42,75,118,170 | MadChess eg exactly |
| C "conservative" | 0,5,10,20,35,60 | 0,10,20,40,70,110 | H2's table as mg, ~2x eg |

Bench scores (bestmove in parentheses; ref bestmoves all unchanged):

| position | reference | A | B | C |
|---|---|---|---|---|
| startpos | cp0 (b1c3) | cp0 | cp0 | cp0 |
| kiwipete | cp70 (e2a6) | cp70 | cp70 | cp70 |
| bookexit1 | cp35 (d4b3) | cp35 | cp35 | cp35 |
| bookexit2 | cp-15 (b1c3) | cp-15 | cp-15 | cp-15 |
| krk | mate3 (e2f3) | mate3 | mate3 | mate3 |
| pawn_endgame | cp95 (e2e3) | **cp117 (+22)** | cp108 (+13) | cp102 (+7) |
| tactical | cp5 (b1c3) | cp5 | cp5 | cp5 |

- **No position with |delta| > 100cp in any gene; zero bestmove flips.**
- The bench suite barely exercises passers (only `pawn_endgame` has
  one: the e2 pawn, rel rank 0, black king e5 at distance 3 from e8 →
  75% scale). The static-MAE signal must come from the pookie screen;
  the bench here is a sanity/no-wild-swings guard, and it is clean.
- Node counts shift slightly (expected: eval changes move ordering
  inside the tree); KRK nodes identical (15438) in all genes.

Static probe examples (gene A, `--eval` mode, hand-verified): lone
passer a5 vs king e8 = 185 (100+5 PST+80 eg); same vs king c8 = 145
(50% scale); vs king a8 = 105 (0%); vs king h8 = 985 (+800
unstoppable); same with a black knight added = −113 (gate closed);
c7 passer vs far king = 1090 (140+800 unstoppable); doubled a2+a3 =
245 (front twin only).

## 3. Tests (src/main.rs, run with `cargo test --release`)

**144 + 4 pass** (baseline was 139 + 4; +5 new tests), **clippy
--release --all-targets clean** (0 warnings).

New tests:
- `test_eval_passed_pawn_rank_and_taper` — pins the eg table exactly
  at phase 0 (185), the taper arithmetic at phase 500 (676:
  (40·500+80·1900)/2400 = 71), and the mg table exactly at phase
  3300 ≥ cap (645).
- `test_eval_passed_pawn_king_distance` — the distance ladder on one
  passer (king on promo square 105 / d1 125 / d2 145 / in-square 125 /
  d4 185 / d7 unstoppable 985) and the defender-material gate (−113).
- `test_eval_passed_pawn_detection_edges` — doubled pawns (front twin
  only: 245 = 140 + 105, back twin adds material+PST only), connected
  passers both score (350), adjacent-file enemy pawn ahead blocks vs
  behind doesn't (150), passer blocked by enemy rook still scores the
  rank bonus (−319), blocked by own piece (469), inert
  first-rank pawn from an invalid FEN (−100, no panic).
- `test_eval_passed_pawn_mirror_symmetry` — 16 passer FENs (incl.
  unstoppable, doubled, blocked, ep) must negate under the color
  mirror, plus explicit black-perspective pins (−125, −985, −245).
  Three passer FENs were also added to the shared
  `test_eval_mirror_symmetry` array.
- `test_eval_passed_pawn_turn_independence` — same passer position,
  both turns, same score (the conservative rule-of-the-square reading
  keeps the eval a pure function of the position).

Existing pins UPDATED (scores will change — that is the point); every
new value hand-computed in the test comments and cross-checked against
the binary's `--eval` mode:

| test | FEN (case) | old | new | why |
|---|---|---|---|---|
| piece_values | P b3, no black pawns | 95 | 121 | +26 passer (eg 35 × 75% king dist 3) |
| piece_values | P a2, no black pawns | 105 | 125 | +20 passer (eg 20 × 100%) |
| capture | after exd5 | 125 | 145 | +20 passer (eg 80 × 25% king dist 1) |
| promotion | c7 before promoting | 150 | 1090 | +140 eg + 800 unstoppable |
| promotion | black mirror c2 | −150 | −1090 | mirror of the above |
| en_passant | before exd6 | 5 | 844 | both pawns passed: e5 +880 (80+800 unstoppable), d5 −41 (55 × 75%) |
| en_passant | after exd6 | 130 | 1040 | d6 passer +910 (110+800 unstoppable) |

Unchanged and verified: startpos 0, after 1.e4 40 / 1...e5 0 (no
passers — mirrored pawns block each other), Ruy Lopez 15, castling
pins, king-taper pins (the `tapered_value` refactor is
arithmetic-identical), turn-independence 460 (black king sits ON the
promotion square e8 → 0% scale → passer bonus 0), all search tests
incl. mate-in-one/two, stalemate-at-horizon, startpos depth-3 = 50
(no passer arises within 3 plies + q-captures from startpos).

## 4. Oracles (UCI, driven with the select/sleep pattern)

Byte-identical to the reference for gene A (and mate-identical for B/C):

| oracle | depth | reference | E5-a |
|---|---|---|---|
| KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1` | 1 / 3 | cp516 b8b7 / cp518 b8b7 | identical |
| KRK | 6 (stops at d5) | **mate3 e2f3**, 15438 nodes | **mate3 e2f3**, 15438 nodes |
| stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` | 1 / 2 / 6 | cp0 e6f7 (Kf7!), 16/38/974 nodes | identical |

Mate scores preserved; the stalemate oracle has no passers (all four
pawns block each other) so its eval is untouched by construction.

## 5. Self-play vs greedy

`tools/match.py --opponent greedy --games 8 --movetime 100 --seed 42`:

| engine | result |
|---|---|
| reference (main 3c102ad) | 8W 0D 0L (100%) |
| E5-a gene A | **8W 0D 0L (100%)** — all checkmates, 21–62 plies |

Must-not-lose satisfied; identical to baseline.

## 6. Problems / notes

- The local bench cannot measure the pre-registered MAE target; the
  bench suite contains exactly one passer position. Local evidence is
  therefore: clean tests, clean clippy, no wild score swings, no
  bestmove flips, oracles byte-identical, self-play no regression.
- H2 context (EXPERIMENTS.md): flat passed-pawn bonuses were
  net-negative on this dataset and the PAWN_TABLE already prices
  advancement. The taper + king-distance + unstoppable interactions
  are the untested axes; if the pookie screen regresses, gene C
  (H2's table, tapered) is the minimal-deviation fallback, and the
  unstoppable +800 is the first gene to suspect (it dominates KPK-like
  statics: a won KPK scores ~+1090 statically).
- Eval cost: passed-pawn detection is ≤3×7 square checks per pawn,
  paid only for pawns; king lookup is lazy (only when a passer
  exists). No measured nps regression of concern on the bench
  (within run-to-run noise, arm64 local).
- `PHASE_TAPER_CAP` rename touches 5 comment lines in main.rs;
  `tapered_value` refactor verified by the existing king-taper pins.

## 7. Recommendation vs the pre-registered target

**Local verdict: KEEP candidate — clean implementation, all guards
green.** The pre-registered target (endgame-bucket static MAE −3%,
full dev within +0.5%, equal bucket within +2%) is **PENDING the
pookie screen by the main agent**; nothing local can confirm or
refute it. Recommend the main agent screen gene A as left in the
diff; genes B and C benches are recorded above if a re-spin is
needed (B = MadChess weights, C = H2-table-tapered conservative).
Ship rule reminder: an eval edit stays only if held-out MAE improves
AND slow-loop winrate does not regress.

## 8. Merge-conflict cross-read (sibling E5 worktrees)

Cross-checked 2026-12-31 21:35 CET: **no sibling E5-LOG.md exists
yet** (e5b/e5c still in progress), so no log cross-reading was
possible at write time — re-check before merge. Conflict surface
from `git diff --stat`:

| worktree | files touched | vs e5-a |
|---|---|---|
| e5a (mine) | eval.rs +183/−17, main.rs +250/−18 | — |
| e5b (drawish scales) | eval.rs +264/−9 only | conflicts in `evaluate()`; e5b does not touch main.rs |
| e5c (mop-up + king activity) | eval.rs +201, main.rs +221 | conflicts in `evaluate()` AND the main.rs test module |

Expected conflict points when merging all three:
1. `BasicEval::evaluate()` in src/eval.rs — all three add terms to
   the same piece loop (mine adds the `Kind::Pawn` branch after the
   bishop count).
2. The taper plumbing — mine renamed `KING_TAPER_CAP` →
   `PHASE_TAPER_CAP` and added `tapered_value()`; siblings editing
   the same lines will conflict (resolve by keeping one shared
   helper + cap).
3. src/main.rs test module (e5a × e5c): the shared
   `test_eval_mirror_symmetry` FEN array (E2 hit the same 4-way
   conflict) and the eval-test section ordering; my four updated
   pins (piece_values/capture/promotion/en_passant) may also
   interact with e5c's pins if it changed the same FENs.
4. `game_phase` doc comment (mine now mentions passed pawns).

Nothing outside this worktree was touched; no commit, no push, no
ssh. Gene A binaries for A/B/C preserved at /tmp/e5a_gene{A,B,C}
(ephemeral) — the tables above fully reconstruct them.
