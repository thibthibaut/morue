# E6-LOG — E6-c: KQKP / KBNK / fortress eval recognizers

Worktree: `/Users/thibaut/ws/morue-e6c` (branch `e6-c`). Base: main @ 4973875.
Pre-registration: `/Users/thibaut/ws/morue/BASELINE_E6.md` § E6-c.
Idea source: `/Users/thibaut/ws/morue/experiments/icca-scout.md` (ideas #2, #3).
Date: 2027-01-01 (session date). Implementer: local only, no remote machine.

## 0. Summary

- **Recognizers shipped (all three, eval-level, in `src/eval.rs`):**
  1. **KQKP win-region bonus** — exact K+Q vs K+P signature, defender pawn
     on its 7th on a rook/bishop file, attacking king inside the
     oracle-verified win box (|Δfile|≤4, |Δrank|≤3 from the promotion
     square) → +`KQKP_WIN_BONUS` (50) added to the attacker's score,
     only when the score already favors the attacker.
  2. **KBNK correct-corner scale** — exact K+B+N vs K signature; the
     attacker's advantage is scaled by (8−d)/8 with d = published
     Isenberg Manhattan corner distance (0..7) to the bishop-color
     corner; never reaches zero (d≤7<8), applies only to
     attacker-favorable scores.
  3. **Ram-fence fortress cap** (stretch gene, 1 pattern) — array-BFS
     port of the published CPW "Blockage Detection" algorithm with
     conservative additions (≥3 rams, flood may not touch defender
     pawns, kings on opposite sides); caps the advantaged side's eval
     at `FORTRESS_DRAW_CAP` (0).
- **Pre-registered KQKP draw-cap gene REJECTED (major negative
  result):** the scout's published win area ("Chebyshev ≥ 4 to the
  promotion square AND Manhattan < 8", CPW "Queen versus Pawn")
  implemented as a draw classifier zeroes **20,204 genuine attacker
  wins** out of 163,232 classified draws (exhaustive over the complete
  3,415,024-position firing domain, both sides to move, against an
  independent retrograde oracle). Ground truth shows the opposite of
  the scout's reading: with the defender's RP/BP on the 7th, the
  attacker wins when its king is CLOSE to the promotion square.
- **Oracle bug found and fixed during verification (§6.1):** the
  retrograde oracle's `gen_legal` left captured pieces on the board for
  the king-safety check, wrongly filtering captures of checking pieces.
  Caught by differential testing against python-chess after a dev-set
  MAE attribution looked wrong; fixed, all families re-solved, and the
  fixed oracle now passes an independent-move-generation cross-check
  (8,400 random positions × 2 seeds, 0 mismatches). All ground-truth
  numbers in this log are from the FIXED oracle; the bug's blast radius
  is quantified in §6.1.
- **Local verification (final binary):** 159 tests pass (155 unit + 4
  integration, including a zero-allocation eval regression test),
  clippy clean, eval hot path allocation-free (ram_fence_blocked uses
  fixed-capacity stack bitmaps; before fix: 176 allocations / 48 eval
  calls, after: 0 — see §6.9),
  bench d6 vs reference identical (nodes/scores/bestmoves), UCI oracles
  identical, self-play 8W 0D 0L vs greedy, bulk evals 0 sign flips over
  3,010 positions, local MAE proxy on the canonical 46,553-position dev
  set improves every bucket (FULL −0.077%, equal −0.053%, endgame
  −0.244%, decisive −0.013%) with 0 sign flips.
- **Pre-registered target** (endgame + equal bucket static MAE
  improvement beyond band, no bucket regresses > +2%) is screened
  LATER by the main agent on pookie — this log provides the local
  measurements only. Local magnitude is small (within noise on the
  random dev slice; only 24 positions fire); see §6.8 and §10.
- **Deferred:** KQKP bishop-pawn luff case + discovered-check
  exceptions; KQKP pawn-on-6th exceptions; Tsvetkov Q-vs-R fortress
  pattern; blockage search interaction (beta narrowing — pre-registered
  as stretch, eval-level only); ram-fence "drowning" refinement.

## 1. Source verification (scout summary vs primary sources)

| Scout claim | Primary source | Verdict |
|---|---|---|
| KQKP RP win area: "Chebyshev >= 4 to the promotion square AND Manhattan < 8" | chessprogramming.org "Queen versus Pawn" | **Contradicted over the full domain.** Implemented as a draw classifier and verified exhaustively against the fixed independent oracle (§6.2): 20,204 of 163,232 classified draws are genuine attacker wins. The oracle shows the attacker wins when its king is CLOSE to the promotion square (it covers corner escape squares, supports Qxp, or mates after promotion); far kings still win with specific queen placements (tactical shots). The published sentence does not hold as stated over the full KQKP7 domain — trust the oracle; discrepancy documented here per the brief. |
| KQKP BP lee/luff sub-cases, critical squares | CPW "Queen versus Pawn" + Wikipedia "Queen versus pawn endgame" | Partially modeled: the shipped bonus gate covers RP and BP files uniformly (box around the promotion square); the lee/luff critical-square theory is NOT separately modeled (deferred, §5). Wikipedia pins verified against the oracle (§6.2): RP stalemate D ✓, RP win W ✓, BP trap D ✓, BP lee win W ✓. |
| KQKP center/knight pawns on 7th are wins | Wikipedia | Matches — those files get no term (explicit file-class match). |
| KBNK: mate only in bishop-color corner; Manhattan corner-distance table (Gerd Isenberg) | CPW "KBNK Endgame" | Matches. Table pinned exhaustively in `test_kbnk_distance_table_full_pin` (all 64 bishop squares × 64 king squares, both square colors). |
| Fortress/blockage: ram fence, ≥3 rams, king flood fill, scale toward draw | CPW "Blockage Detection" (David/Felner/Netanyahu 2004) + sample FEN; CPW "Fortress" (Guid & Bratko 2012) | Matches. Array-board port with two conservative additions (§2). Sample FEN proven a draw by a machine-verified hand proof (§6.7). Tsvetkov pattern deferred. |

## 2. Design and genes

All recognizers live in `src/eval.rs`, gated on exact material
signatures computed in the eval's single board pass. All are
turn-independent (White-perspective contract) and mirror-symmetric by
construction (verified by
`test_eval_recognizers_mirror_symmetry_and_turn_independence` and by
direct odd-symmetry pins in `test_eval_recognizer_helper_contracts`).

### Gene list

| Gene | Constant | Values tried | Meaning |
|---|---|---|---|
| KQKP win bonus | `KQKP_WIN_BONUS` | 50 (shipped), 100 (tried, §7) | cp added to the attacker when the box gate fires |
| KQKP win box | `KQKP_BOX_FILES = 4`, `KQKP_BOX_RANKS = 3` | fixed (oracle-verified, §6.2) | half-extents around the promotion square |
| KBNK scale base | `KBNK_SCALE_BASE` | 8 (shipped), 14 (tried, §7) | advantage scaled by (base−d)/base; 8 is the smallest integer > 7, i.e. the strongest scale that never zeroes |
| Fortress cap | `FORTRESS_DRAW_CAP` | 0 (shipped), 100 (tried, §7) | cap on the advantaged side when the fence fires |
| Ram precondition | `RAM_FENCE_MIN_RAMS = 3` | fixed (published) | minimum rams for the fence claim |

### KQKP win-region bonus

Signature: exactly 4 pieces, one side K+Q (attacker), other K+P
(defender); defender pawn on its 7th rank (`pawn_promotion_rank()`).
File-dependence is an explicit match: files a/h (rook pawn) and c/f
(bishop pawn) carry the corner win/draw theory and are eligible;
files b/d/e/g (knight/center pawns) are wins anyway (Wikipedia) and
get no term. Gate: attacking king inside the win box around the
promotion square (|Δfile| ≤ 4, |Δrank| ≤ 3). When it fires,
`add_advantage` adds the bonus to the attacker's score **only when the
score already favors the attacker** — the bonus can never zero, cap,
or sign-flip anything (win-flip guard by construction, §3). Oracle
precision of the box over the full domain (fixed oracle, §6.2):
**RP 100.00% win_any, BP 96.93% win_any**; win_both 42.32% / 37.74%
(the turn-independent eval must compromise on positions that are wins
only with the attacker to move — the bonus is additive-only, so this
compromise cannot hide a win).

### KBNK recognizer

Signature: exactly 4 pieces, one side K+B+N (attacker), other lone K.
`d = kbnk_distance(bishop_sq, def_king_sq)` = published Manhattan
distance to the closest corner of the bishop's square color (a1/h8
dark, a8/h1 light; a1 is dark). The attacker's advantage is scaled by
`(KBNK_SCALE_BASE − d) / KBNK_SCALE_BASE`, applied ONLY when the score
already favors the attacker (`scale_advantage`). Since d ≤ 7 < base,
the scale never reaches zero and never flips the sign. Design note vs
pre-registration ("scale instead of flat material"): the multiplicative
scale on the total score was chosen over replacing material, because
replacing material could zero a genuine win (KBNK is always a
theoretical win); the scale keeps material intact and only shapes the
gradient toward the correct corner.

### Fortress / ram-fence recognizer (stretch gene, 1 pattern)

Gate: pure pawn endgame (kings + pawns only), strict pawn-count
advantage; the advantaged side is the candidate "advancing" side.
`ram_fence_blocked(board, adv)` mirrors squares (rank flip) for Black
so the advancing side always moves up — exactly color-symmetric.
Published algorithm port (CPW "Blockage Detection"):
1. rams = advancing pawns with a defender pawn directly in front;
   require ≥ 3 (published precondition);
2. fence = rams, extended 4× through advancing pawns blocked by own
   rams, plus all squares the defender's pawns attack;
3. flood fill (array BFS over the 8-neighborhood) from the advancing
   base rank and everything below the lowest fence square, stopping at
   fence squares; breakthrough = flood reaches a square above the
   highest fence square → no claim.
Conservative additions (replacing the published bitboard "drowning"
refinement, which is omitted): the flood may not touch any defender
pawn, and the kings must sit on opposite sides (advancing king inside
the flood, defending king outside). Conservative = fires less often,
never on a penetrable fence. When it fires, the advantaged side's
evaluation is capped at `FORTRESS_DRAW_CAP` via `cap_advantage`
(min/max form, exactly odd-symmetric).

## 3. Win-flip protection (the critical guard)

Every recognizer has an explicit win condition, and the three
advantage helpers are pinned directly:

- **KQKP**: additive bonus only, only onto an already-favored side —
  cannot zero/cap/sign-flip by construction. Win counterexample:
  `test_eval_kqkp_genuine_win_not_hidden` (in-box position is mate in
  one Qxa2#, search must find it; eval = base + bonus, still
  positive). Outside-box positions (including oracle-verified draws
  like the Wikipedia stalemate line) keep their full eval — no unsafe
  cap exists anywhere in the design.
- **KBNK**: scale never reaches zero (d ≤ 7 < base 8) and applies only
  to attacker-favorable scores. Win counterexample:
  `test_eval_kbnk_wrong_corner_still_winning` (defender king at
  maximum distance in the wrong corner still evaluates positive).
- **Fortress**: conservative fence (≥3 rams, no flood contact with
  defender pawns, kings on opposite sides) + the published sample
  proven a draw (§6.7). The cap itself is sign-preserving:
  `cap_advantage`'s min/max form reduces the advantage to
  FORTRESS_DRAW_CAP without ever crossing zero. Win counterexample:
  `test_eval_fortress_gap_not_capped` (open file → flood breaks
  through → no claim, eval stays at the hand-computed 120).
- **Helper contracts** (`test_eval_recognizer_helper_contracts`):
  `add_advantage` / `cap_advantage` / `scale_advantage` are pinned to
  leave other-side-favored scores untouched, never flip sign, and be
  exactly odd-symmetric under color mirror.

**Mutation checks (all caught by tests, code restored after each):**

1. **Mutation A — win-box condition removed** (bonus fires anywhere in
   the KQKP signature): `test_eval_kqkp_no_bonus_outside_box` FAILS.
   This is the pre-registration's required "remove the win-area
   condition, show a test fails" check for the shipped design.
2. **Mutation B — favored-side check removed from `add_advantage`**:
   `test_eval_recognizer_helper_contracts` FAILS (zero/other-side
   scores would move).
3. **Mutation C — ≥3 rams precondition disabled**:
   `test_eval_fortress_requires_three_rams` FAILS.

## 4. Tests

`cargo test --release`: **155 passed + 4 passed (integration), 0
failed** (6 ignored are pre-existing slow tests).
`cargo clippy --release --all-targets`: **0 warnings**.

New tests (all in src/main.rs, values hand-computed from the PSTs and
cross-checked against the reference binary):

- `test_eval_kqkp_win_bonus_in_box` — a-file (base 762 → 812) and
  h-file twin (762 → 812); box boundary |Δf|=4, |Δr|=2/3.
- `test_eval_kqkp_no_bonus_outside_box` — WK h8 far (base 755, no
  term); Wikipedia stalemate-line end (oracle-verified draw, base 755,
  full eval kept — no unsafe cap).
- `test_eval_kqkp_bonus_mirror_turn_and_sign` — mirror negates,
  both stm equal, sign preserved both colors.
- `test_eval_kqkp_genuine_win_not_hidden` — base 754 → 804 plus
  search-level mate-in-1 Qxa2# (d2a2, MATE_SCORE−1).
- `test_eval_kqkp_bonus_gates` — center pawn file (752), knight pawn
  file (749), pawn not on 7th (795), five pieces (no term).
- `test_eval_recognizer_helper_contracts` — direct pins of
  add/cap/scale: other-side untouched, zero untouched, never-zero
  scale, odd-symmetry over sample scores × distances.
- `test_kbnk_distance_table_full_pin` — published Isenberg table, all
  64×64 bishop/king square pairs, both square colors.
- `test_eval_kbnk_scale_and_gradient` — 672 → 84 at d=7; 672 unscaled
  at d=0; gradient prefers the correct corner.
- `test_eval_kbnk_wrong_corner_still_winning` — win-flip
  counterexample, still positive.
- `test_eval_kbnk_signature_gates` — KB vs K unscaled; KBNK+pawn
  unscaled.
- `test_eval_fortress_published_sample_capped` — published sample
  (base 265 → 0) + color mirror.
- `test_eval_fortress_gap_not_capped` — win-flip counterexample
  (base 120 stays full).
- `test_eval_fortress_requires_three_rams` — mutation C target.
- `test_eval_fortress_pawn_endgame_gate` — piece gate, equal-pawns
  gate.
- `test_eval_recognizers_mirror_symmetry_and_turn_independence` — 7
  recognizer FENs × mirror + both side-to-move variants.
- `alloc_check::test_eval_allocates_zero` — allocation regression
  check: a thread-local counting global allocator exists in TEST
  BUILDS ONLY (cfg(test)); the test proves the counter works, then
  asserts **0 allocations** across 48 pure `evaluate()` calls covering
  every recognizer firing (before the §8 allocation fix: 176).

## 5. Deferred / not modeled (honest list)

- KQKP bishop-pawn LUFF case and the discovered-check exceptions: not
  modeled; the shipped box gate covers BP files uniformly (precision
  96.93% win_any, §6.2).
- KQKP positions with the pawn on the 6th rank (Wikipedia lists drawing
  exceptions): not modeled.
- Tsvetkov Q-vs-R fortress pattern (CPW "Fortress"): deferred — needs
  5-piece verification infrastructure beyond the ram fence.
- Blockage search interaction (`beta = DRAW_SCORE` narrowing at
  interior nodes): pre-registered as stretch; eval-level only.
- The ram-fence "drowning" refinement (flood captures undefended
  defender pawns and recomputes the fence): replaced by the
  conservative no-contact guard (§2).
- KQKP draw classification entirely: disproven (§6.2) — no draw-cap
  gene ships.

## 6. Verification

### 6.1 Independent oracle — and the bug found during verification

`tools/retro_oracle.rs` (standalone, std-only, rustc-compiled — not
part of the crate): from-scratch retrograde tablebase solving exact WDL
(side-to-move perspective) for KQK, KRK, KPK (both colors), KQ vs
KQ/KR/KB/KN (both orientations), and KQKP with the defender pawn on its
7th rank (both defender colors). Modeled simplifications, exact for
every state reachable from these families: no castling, no en passant.
Constants KK/KBK/KNK = draw.

**Bug found (2027-01-01, during this experiment's verification):**
the local MAE proxy (§6.8) attributed a +50 MAE harm to KQKP bonus
fires whose cloud labels said draw; hand analysis with python-chess
showed one fire (`8/8/8/8/5K2/8/5pk1/Q7 b`) was a draw while the
oracle said the defender wins. Differential tracing (new `debug`
subcommand) on the KQKQ successor position
`8/8/8/8/5K2/8/6k1/Q4q2 w` showed the oracle's move generation
**missing the capture Qa1xf1+**: `gen_legal` moved the capturing piece
onto the target square but never removed the captured piece, so the
captured queen kept "attacking" along the f-file and the capture was
wrongly filtered as leaving the king in check. Root cause: stale
captured piece in the king-safety check.

**Fix:** park the captured piece off-board (sentinel) before the
safety check; occupancy rebuilt without it. **Re-solved all families**
(~11 min). **Blast radius (old vs new .bin):** F1a/F1b (KQKP7 — this
experiment's ground truth): 465,126 states changed (1.39%; top
migration L→D 304,718 — the bug had marked drawing states as losses);
F4a KQKQ 6,559,816 (19.55%); F5a/b 1,714,944 (5.11%); F6a/b 625,104
(1.86%); F7a/b 282,496 (0.84%); F2/F3/F8 (KQK/KRK/KPK) **0 changed**
(no ray-piece captures at distance in those families).

**Validation of the fixed oracle:**
- Structural validation KQK/KRK (`retro_oracle validate`): **0
  violations**.
- Mirror consistency F1a vs F1b: 2,776,260 states, **0 mismatches**.
- **Independent-move-generation cross-check**
  (`tools/validate_oracle_xcheck.py`): for 8,400 random valid positions
  across 7 families (both KQKP7 orientations, KQKQ, KPK×2, KQK×2),
  the expected WDL is recomputed from **python-chess's** legal move
  generation plus oracle lookups of successors, and compared with the
  oracle's own value: **0 mismatches, 0 validity flags, two seeds**
  (7 and 99). This is the check that would have caught the bug.
- Wikipedia published-line pins: 4/4 OK (§6.2).
- Previously-wrong positions re-queried: all now agree with
  python-chess hand analysis (e.g. the F4a position is D; dev fire 2
  is D for defender-to-move / W for attacker-to-move).

All ground-truth numbers below are from the FIXED oracle. The buggy
data is preserved in `target/oracle_buggy/` for comparison.

### 6.2 Exhaustive KQKP ground truth (fixed oracle)

`tools/kqkp_ground_truth.py` enumerates the COMPLETE domain — every
KQKP placement with the defender pawn on its 7th rank on a/h/c/f
files, both defender colors, all king/queen squares — 1,707,512
placements × both sides to move = 3,415,024 positions (621,104
illegal placements skipped), and queries the oracle for every one.

**Shipped box-gate precision (fired placements):**

| gate | class | fired (per def color) | win_any | win_both |
|---|---|---|---|---|
| box (shipped) | RP | 78,840 | **100.00%** | 42.32% |
| box (shipped) | BP | 110,688 | **96.93%** | 37.74% |
| box+def-king-zone (rejected variant) | RP | 3,658 | 100.00% | 51.83% |
| box+def-king-zone (rejected variant) | BP | 9,036 | 81.14% | 20.78% |

The def-king zone gate hurts BP precision (81.14% vs 96.93%) — the
shipped gate has no def-king condition. win_both < win_any is the
turn-independent compromise: many box positions are wins only with
the attacker to move; the additive-only bonus cannot hide a win there.

**Full-domain context:** attacker wins (win_any) 95.51% of RP and
89.10% of BP placements overall; among NOT-fired placements, 93.68%
(RP) / 83.71% (BP) are still attacker wins — the bonus has low recall
but fires only where precision is high, which is the safe direction
for an additive term.

**Pre-registered draw-cap gene — REJECTED (corrected number):**
`tools/verify_kqkp.py` re-run with the old draw-cap binary
(rebuilt from the pre-rewrite eval.rs) against the FIXED oracle over
the complete firing domain (3,415,024 positions): classified draws
163,232 (firing set unchanged — deterministic code), of which
**20,204 are genuine attacker wins** (BP 5,444 + RP 4,658 per defender
color), 113,404 true draws, 7,024 attacker losses, 22,600 illegal.
Draw coverage 13.5% (1,789/13,289 sampled true draws caught). The
negative result is robust to the oracle fix (20,204 vs 20,128 with
the buggy oracle): the scout's win-area draw classifier zeroes
one in eight of its classified draws. Example win-flips:
`8/8/8/8/8/8/p7/k1KQ4 w` (oracle W, capped to 0), and the whole
`k1K5` queen-placement family.

**Wikipedia pins (fixed oracle):** RP stalemate
`7K/8/8/8/8/1Q6/p7/k7 w` = D ✓; RP win `8/8/8/3Q4/8/4K3/p7/k7 w` =
W ✓; BP trap `7K/8/8/8/8/8/2p1Q3/k7 w` = D ✓; BP lee win
`8/8/8/8/2K5/8/2p1Q3/k7 w` = W ✓. (A fifth exploratory KQKQ pin in
`verify_kqkp.py` had a swapped king/queen FEN; fixed to
`8/8/8/8/8/3K4/3Q4/qk6 w`, which is mate-in-1 Qc2# and the oracle
correctly says W.)

### 6.3 Bench d6 vs reference (final binary)

`uv run --with python-chess /Users/thibaut/ws/morue/tools/search_eval.py
bench --engine <binary> --depth 6`, final binary vs
`/Users/thibaut/ws/morue-main-ref/moruesec`:

| position | nodes mine | nodes ref | score mine | score ref | bestmove mine | bestmove ref |
|---|---|---|---|---|---|---|
| startpos | 63444 | 63444 | cp0 | cp0 | b1c3 | b1c3 |
| kiwipete | 780305 | 780305 | cp70 | cp70 | e2a6 | e2a6 |
| bookexit1 | 224920 | 224920 | cp35 | cp35 | d4b3 | d4b3 |
| bookexit2 | 209849 | 209849 | cp-15 | cp-15 | b1c3 | b1c3 |
| krk | 15438 | 15438 | mate3 | mate3 | e2f3 | e2f3 |
| pawn_endgame | 2311 | 2311 | cp95 | cp95 | e2e3 | e2e3 |
| tactical | 195752 | 195752 | cp5 | cp5 | b1c3 | b1c3 |

All node counts, scores and bestmoves IDENTICAL at depth 6 (also
identical under the KQKP_WIN_BONUS=100 gene trial): no |delta| > 100cp,
no bestmove flips — no recognizer fires in any bench position. (nps
differs run-to-run under sibling load — flagged as noise only; node
counts are the deterministic signal.)

### 6.4 UCI oracles (final binary)

- KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`: `info depth 5 score mate 3
  nodes 15438`, bestmove e2f3 — identical to reference.
- Stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1`: `info depth 6 score
  cp 0 nodes 974`, bestmove e6f7 — identical to reference.

### 6.5 Self-play vs greedy (final binary)

`tools/match.py --engine ./target/release/moruesec --opponent greedy
--games 8 --depth 6`: **8W 0D 0L 0E, 100%** (4 wins as White, 4 as
Black, all by checkmate). Also 8W under the KQKP_WIN_BONUS=100 gene
trial (identical game plies — no KQKP7 position arose).

### 6.6 Bulk static evals (final binary)

3,010 positions through `--eval` (1,500 random KQKP-7th placements ×
both side-to-move + pinned recognizer FENs + startpos/kiwipete), mine
vs reference: **561 differ, 0 sign flips, max |delta| 588**. Breakdown
by delta: +50 × 559 (KQKP win bonus; 278 placements × 2 stm + 3 pinned
FENs — turn-independent as designed), −588 × 1 (KBNK scale at max
corner distance, pinned FEN), −265 × 1 (fortress cap on the published
sample). Middlegame positions identical.

### 6.7 Fortress sample truth check (machine-verified hand proof)

A full clock-less retrograde of the published sample FEN
`4k3/8/3pPp2/1p1P1P1p/1P5P/5P2/3K4/8 w - - 0 1` was attempted and is
intractable (promotion lines explode the reachable subgraph; the
with-clock variant exploded past 5.5M states and was abandoned).
Instead the draw was proven by hand with every load-bearing step
machine-verified via python-chess:

1. White's only pawn moves: e6e7, f3f4 (rest are king moves) ✓
2. Black has NO pawn moves (all four pawns rammed head-on) ✓
3. After 1.e7 Black's moves are exactly Kd7/Kxe7/Kf7 (d8/f8 attacked
   by the e7 pawn); e7 is defended by nothing ✓
4. After 1.e7 Kxe7 the only remaining pawn move on either side is
   f3f4; after that, none ✓
5. White-king BFS reachable set (pawns static, black king ignored —
   sound direction): ranks 1–4 only, 26 squares; the rank-5 wall
   (a4/c4/c5/e5/g4/g5 attacked by black pawns; b5/d5/f5/h5 occupied)
   never opens because black pawns are permanently frozen (their
   capture squares are attacked by themselves or by white pawns, so no
   white piece can ever stand there) ✓
6. e7 is attacked by no white pawn, and the confined white king can
   never reach rank 6–7 to defend it → Black's strategy "park on e7,
   else Kxe7" prevents promotion forever; no mate is possible (white
   pawns cannot attack rank 1; one king cannot mate alone) ✓

Conclusion: the sample is a draw with best play (clock-less fixpoint
and 50-move rule agree), so capping White's +265 to 0 does NOT zero a
genuine win on the pinned sample. For other positions in the pattern
class, soundness rests on the published algorithm + the conservative
guards + the pinned counterexample tests; a full machine proof of the
general recognizer was attempted and is intractable — residual risk
documented here.

### 6.8 Local MAE proxy on the canonical dev set

`tools/mae_dev_local.py` batch-evals the canonical 46,553-position dev
TSV (`/tmp/sample_dev.tsv`, md5 c69bf2733da4ad8d5a10c79da6a4b978,
FEN<TAB> lichess cloud-eval cp label, White-perspective — same
convention as the canonical static_mae_dev panel) through both
binaries' `--eval`. The reference reproduces the canonical baselines
(138.6 / 107.3 / 158.4) exactly, validating the label convention.
Canonical buckets: equal |label|<100, endgame <10 pieces, decisive
|label|≥300.

| bucket | n | MAE mine | MAE ref | delta | delta% |
|---|---|---|---|---|---|
| FULL | 46,553 | 138.5064 | 138.6132 | −0.1069 | **−0.077%** |
| equal | 38,921 | 107.2476 | 107.3045 | −0.0569 | **−0.053%** |
| endgame | 11,844 | 158.0422 | 158.4295 | −0.3873 | **−0.244%** |
| decisive | 4,327 | 403.5713 | 403.6245 | −0.0532 | **−0.013%** |

All buckets improve; no bucket regresses (guard: > +2%). 24 positions
fire (19 endgame / 16 equal / 1 decisive — buckets overlap), **0 sign
flips**. Per-recognizer attribution of the 24 fires (MAE delta vs
label, positive = hurt):

- **KBNK scale: 13 fires, −4,727 cp total** (helped on every fire;
  cloud labels for KBNK are modest 0–315 while flat material says
  ~660 — caveat: KBNK is always a theoretical win and several labels
  are 0, i.e. shallow cloud evals; part of this gain fits shallow
  labels, not true strength).
- **Fortress cap: 6 fires, −498 cp total** (5 helped, 1 hurt +59).
- **KQKP bonus: 5 fires, +250 cp total** (hurt on all 5). Under the
  FIXED oracle all 5 are win_any-not-win_both: attacker-to-move = W,
  defender-to-move = D, and the dev FENs are all defender-to-move with
  cloud label 0. The turn-independent eval must compromise; the base
  eval already errs ~750 cp on these, the bonus adds 50 more. Effect
  on FULL MAE: +0.005 cp — within noise (SE ≈ 0.5 cp).

Net: the improvement is driven by KBNK + fortress; the KQKP bonus is
locally MAE-neutral-to-slightly-negative on a 5-position stm-biased
sample. `KQKP_WIN_BONUS = 0` is a one-const revert if the pookie
screen dislikes the KQKP subset. The official screen (endgame +
equal bucket, sealed heldout) runs later on pookie.

### 6.9 Ablation study (per-recognizer quantification) and allocation fix

`tools/ablation.py` builds six variants (each recognizer block
disabled in turn; src/eval.rs restored from git after every build) and
measures each on the canonical 46,553-position dev set (public dev TSV
only — no sealed heldout access). Reference scores cached once;
`none` variant reproduces the reference exactly (sanity).

| variant | fires | sign flips | FULL MAE (delta) | equal (delta) | endgame (delta) | decisive (delta) |
|---|---|---|---|---|---|---|
| none | 0 | 0 | 138.6132 (+0.0000) | 107.3045 (+0.0000) | 158.4295 (+0.0000) | 403.6245 (+0.0000) |
| kqkp only | 5 | 0 | 138.6186 (**+0.0054**) | 107.3109 (+0.0064) | 158.4506 (**+0.0211**) | 403.6245 (+0.0000) |
| kbnk only | 13 | 0 | 138.5117 (−0.1015) | 107.2539 (−0.0505) | 158.0304 (−0.3991) | 403.5713 (−0.0532) |
| fortress only | 6 | 0 | 138.6025 (−0.0107) | 107.2917 (−0.0128) | 158.4202 (−0.0093) | 403.6245 (+0.0000) |
| **kbnk+fortress** | 19 | 0 | **138.5010 (−0.1122)** | **107.2411 (−0.0633)** | **158.0211 (−0.4084)** | 403.5713 (−0.0532) |
| all three (PR #6) | 24 | 0 | 138.5064 (−0.1069) | 107.2476 (−0.0569) | 158.0422 (−0.3873) | 403.5713 (−0.0532) |

Per-recognizer MAE-delta sums vs label: KQKP +250 cp (5 fires, all
defender-to-move win_any-not-win_both), KBNK −4,727 cp (13 fires, all
helped), fortress −498 cp (6 fires, 5 helped / 1 hurt +59).
**Smallest core preserving the measured gain: KBNK + fortress** — it
exceeds the all-three gain on every bucket (−0.1122 vs −0.1069 FULL;
−0.4084 vs −0.3873 endgame) because the KQKP bonus is locally
MAE-negative; KBNK alone captures ~90% of the FULL gain. The lean
review package (separate branch/PR) ships KBNK + fortress only; the
KQKP bonus and its oracle evidence remain in this PR for comparison.

Win-flip counterexamples re-verified per variant (eval mine vs ref):
KQKP mate-in-1 `8/8/8/8/8/1K6/p2Q4/k7 w` = 804 with the bonus active
(754 without; search finds Qxa2#); KQKP oracle-draw pin
`7K/8/8/8/8/1Q6/p7/k7 w` = 755 in every variant (never fires); KBNK
wrong-corner `8/8/8/3N4/3K4/1B6/8/k7 w` = 85 with KBNK active (685
without; still positive); KBNK correct corner = 672 in every variant;
fortress sample = 0 with fortress active (265 without); fortress gap
`7k/8/8/ppp5/PPPP4/8/8/K7 w` = 120 in every variant (never fires).

**Allocation fix (master diff review):** `ram_fence_blocked` allocated
four `Vec<i32>`s (adv_pawns, def_pawns, fence + 4 clones in the
extension loop, flood stack) inside the eval hot path, violating the
binding zero-dynamic-allocation philosophy. Rewritten with fixed
capacity stack storage: `[bool; 64]` bitmaps for pawn sets and fence
(no capacity overflow even on illegal FEN input) and a `[i32; 64]`
bounded flood stack (a square is pushed at most once, so depth ≤ 64).
Evidence: the new `alloc_check::test_eval_allocates_zero` measured
**176 allocations / 48 evaluate() calls before the fix, 0 after**;
behavior preservation proven by **0 score diffs** on all 46,553 dev +
3,010 bulk positions pre-vs-post fix, bench d6 nodes identical to
reference, full test suite + clippy clean. Comment corrected: the
file banner previously claimed every recognizer "can never zero, cap
or sign-flip" — wrong for the fortress cap; now states per-recognizer
guarantees accurately (KQKP additive-only, KBNK never-zero, fortress
cap sign-preserving via min/max).

## 7. Gene value trials

Pinned-FEN evals (`tools`-side batch, format
`kqkp_out_box kqkp_in_box kqkp_in_box_mate kbnk_far kbnk_near
fortress_sample fortress_gap`):

| genes | values |
|---|---|
| shipped (BONUS=50, KBNK_BASE=8, FORTRESS_CAP=0) | 755 812 804 84 672 0 120 |
| BONUS=100 | 755 862 854 84 672 0 120 |
| KBNK_BASE=14 | 755 812 804 **336** 672 0 120 |
| FORTRESS_CAP=100 | 755 812 804 84 672 **100** 120 |

- BONUS=100: bench d6 identical to reference; bulk 561 diffs / 0 sign
  flips; self-play 8W (identical plies). Dev MAE cannot distinguish
  50 vs 100 (fires too rare). 50 shipped as the conservative middle.
- KBNK_BASE=14: weaker scale (far-corner 336 vs 84). 8 shipped — it is
  the smallest integer > 7, i.e. the strongest scale that never
  zeroes a win.
- FORTRESS_CAP=100: sample capped to 100 instead of 0. 0 shipped
  (strongest draw-ward cap; the sample is a proven draw, §6.7).

## 8. Problems encountered

- **Oracle gen_legal capture bug** (§6.1) — the big one. Found by
  differential testing against python-chess after a dev-MAE
  attribution looked wrong; fixed, re-solved, cross-validated. All
  ground-truth numbers in this log are post-fix; the pre-fix numbers
  (20,128 win-flips, 99.6%/97.1% box precision) are superseded.
- **The scout's KQKP win-area reading is backwards over the full
  domain** (§1, §6.2): implemented as drawn, it zeroes 20,204 genuine
  wins. Resolved by shipping the additive win-region bonus instead.
- Two hand-computed test values were initially wrong (misread own
  FEN; misread a pawn-table entry); caught by the tests, corrected
  against the reference binary.
- A test-insertion edit orphaned a `#[test]` attribute (mirror test
  silently not running, helper test running twice); caught by clippy
  warnings + test-count arithmetic, fixed, re-verified each test runs
  exactly once.
- Background processes started with plain `nohup ... &` are killed
  when the invoking shell exits; the runtime's process tools must be
  used.
- The full clock-less retrograde of the fortress sample is
  intractable (promotion lines); replaced by the machine-verified hand
  proof (§6.7).
- Master diff review found `ram_fence_blocked` allocating Vecs in the
  eval hot path (binding philosophy: zero dynamic allocation there).
  Fixed with stack bitmaps + bounded stack; before/after allocation
  counts 176 → 0 per 48 evals, behavior preservation proven by 0 score
  diffs on 49,563 positions (§6.9).
- Machine heavily loaded by sibling subagents; nps noisy (flagged
  only); fixed-depth nodes/scores deterministic and trusted.

## 9. Sibling log cross-read

- **E6-a** (`/Users/thibaut/ws/morue-e6a/E6-LOG.md`, KPK bitbase,
  gene `Blend{cap:300}`): no signature overlap — their probe gates on
  KPK (3 pieces), my recognizers gate on exact 4-piece signatures
  (KQKP, KBNK) or ≥3-ram pawn fences (impossible in KPK). Both touch
  `src/eval.rs`'s evaluate path → textual merge conflict likely;
  merge order is the main agent's call. Their Override-gene search
  pathology (flat +20,000 shuffling outscores promotion) is a useful
  warning for any future full-override KQKP gene — another reason the
  additive-only design was chosen.
- **E6-b** (`/Users/thibaut/ws/morue-e6b/E6-LOG.md`, Texel tuner, left-in
  V2b with `PST_SCALE 100→50`, `BISHOP_PAIR_BONUS 40→29`): **conflict
  warning** — my hand-computed pinned test constants (762, 755, 754,
  752, 749, 795, 672, 84, 265, 120, …) depend on the current PSTs and
  material values; if E6-b's V2b lands first, E6-c's pinned values
  must be recomputed (the recognizer logic itself is value-agnostic;
  only the pins depend on the base eval). Also both modify
  `src/eval.rs` → textual conflict. Coordinate merge order with the
  main agent.
- No other E6 sibling logs existed at cross-read time.

## 10. KEEP/REVERT recommendation

**KEEP all three recognizers, pending the main agent's pookie screen.**

- Safety: win-flip guard holds by construction (additive-only bonus,
  never-zero scale, conservative fence + proven-draw sample) and is
  mutation-checked (3/3 mutations caught); 0 sign flips over 3,010
  bulk positions and 46,553 dev positions; bench d6 identical; UCI
  oracles identical; self-play 8W; mirror symmetry and turn
  independence pinned.
- Correctness evidence: KQKP box gate 100.00% (RP) / 96.93% (BP)
  win_any over the complete domain against a cross-validated
  independent oracle; KBNK table pinned exhaustively against the
  published table; fortress sample proven a draw.
- Local MAE proxy: every bucket improves (endgame −0.244%, equal
  −0.053%, full −0.077%), no bucket regresses — but the magnitude is
  small and within local noise (24 firing positions on the random dev
  slice; SE ≈ 0.5 cp). The pre-registered target ("improvement beyond
  band") may or may not be met on pookie's endgame-enriched buckets —
  that screen decides. If the KQKP subset regresses there,
  `KQKP_WIN_BONUS = 0` is a one-const revert; the KBNK and fortress
  recognizers carry the local gain.
- Honest negatives: the pre-registered KQKP draw-cap gene is
  disproven (20,204 win-flips) and does not ship; the KQKP bonus is
  locally MAE-neutral-to-slightly-negative on its 5 dev fires
  (turn-independent compromise, §6.8); the fortress recognizer's
  general-case soundness rests on the published algorithm + guards,
  not a machine proof (§6.7).
