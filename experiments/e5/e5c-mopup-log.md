# E5-c LOG — Mop-up eval + endgame king activity

- Date: 2026-12-31 (local, Apple Silicon; NO pookie/ssh use)
- Worktree: `/Users/thibaut/ws/morue-e5c`, branch `e5-c`, base `3c102ad`
  (= main pre-E5, same commit as BASELINE_E5.md reference)
- Diff left UNCOMMITTED (rule 2): `src/eval.rs` +301/−1,
  `src/main.rs` +275/−24, plus this new untracked `E5-LOG.md`
  (line counts as of the §10 review-fix addendum; the original
  submission was eval.rs +200/−1, main.rs +194/−27)
- Pre-registered target (BASELINE_E5.md, FIXED): endgame-bucket (<10
  pieces) static MAE −3% or more; full dev MAE within +0.5%; equal
  bucket no regression >+2% (mop-up must not fire in equal positions —
  tested explicitly, see §3). **The MAE screen runs LATER on pookie by
  the main agent — it is PENDING and no local result below substitutes
  for it.**
- Idea source: `experiments/e4/e4-research-eval.md` §1.15 (king-pawn
  tropism 6:3:2, Demoschach) and §1.18 (Chess 4.x mop-up
  `4.7·CMD + 1.6·(14 − MD)`; SF-classic push-to-edge).

## 1. What was implemented (src/eval.rs)

One new term, `endgame_king_bonus(board)`, appended to the
`BasicEval::evaluate()` total. Two components, BOTH gated together on
a material-imbalance threshold (the critical guard):

**Gate.** `material_balance()` (White − Black, kings excluded) must
satisfy `|balance| >= MOPUP_MATERIAL_THRESHOLD = 300` cp ("up a
piece"; gene, pre-registered start value). Below it the term is
exactly 0 — equal and near-equal positions are bit-identical to the
baseline eval. Kingless FENs (from_fen does not enforce kings) return
0 instead of panicking (no unwrap/expect/panic in non-test code).

**Mop-up (Chess 4.x).** For the winning side:
`(MOPUP_W1_TENTHS·CMD + MOPUP_W2_TENTHS·(14 − MD)) / 10` with
`MOPUP_W1_TENTHS = 47`, `MOPUP_W2_TENTHS = 16` — the pre-registered
4.7 / 1.6 genes stored exactly in tenths of a centipawn. `CMD` =
center Manhattan distance of the LOSING king (0 on the d4/e4/d5/e5
band, 6 in a corner; pushes the loser to the edge/corner), `MD` =
Manhattan distance between the kings (14 − MD rewards the winner
closing in; 14 is the board maximum so the term is always
non-negative). Max ≈ 49 cp: tie-break scale, far below any material
value.

**King-pawn tropism (6:3:2).** Penalty on the winning side:
`TROPISM_CP_PER_UNIT · (6·d1 + 3·d2 + 2·d3) / (sum of present
weights)`, gene start `TROPISM_CP_PER_UNIT = 3` cp per unit of
weighted-average Manhattan distance from the winning king to the
nearest pawn of each class. morue has no passed/backward pawn
classification (that is E5-a / E2-c territory), so the Demoschach
classes are approximated, documented in the code:
- weight 6: the winning side's own MOST ADVANCED pawn (promotion
  candidate the king must escort),
- weight 3: the nearest ENEMY pawn (blockade/round-up target),
- weight 2: the nearest remaining OWN pawn.
Classes with no pawn contribute nothing; no pawns at all → penalty 0
(pure piece endgames get pure mop-up).

The net (`mopup − tropism`) is added to the winning side (negated for
Black). It can go negative when the winning king is badly placed —
that penalizes the winner's poor king placement, which is the
intended gradient; the ≥300 cp material lead always dominates it
(net ∈ [−42, +49], so |net| ≤ 49 cp — review E-nit fixed). Mirror
symmetry holds by construction
(CMD is rank-symmetric, Manhattan distances are mirror-invariant,
own/enemy classes swap with the colors) and is pinned by tests.

Deliberate simplifications (documented, pinned by tests):
- Gate is material-only (the pre-registered form); the classic
  extra condition "defender has no pawns" (E4 §1.18 pitfall list) is
  NOT applied — listed as a sweep candidate in §7.
- Tropism uses Manhattan distance everywhere (consistent with the
  mop-up formula and the E4 research text).
- No clamp on the net term (see above).

## 2. Local bench vs reference (depth 6, fixed)

Reference = `/Users/thibaut/ws/morue-main-ref/moruesec` (main
`3c102ad`). Protocol: `tools/search_eval.py bench --depth 6`. The
worktree's unmodified build matched the reference byte-exactly
(scores, nodes, bestmoves) before the edit.

Canonical suite (`tools/search_eval.py bench --depth 6`):

| position | reference | E5-c | delta | bestmove flip |
|---|---|---|---|---|
| startpos | cp0 (b1c3) | cp0 | 0 | no |
| kiwipete | cp70 (e2a6) | cp70 | 0 | no |
| bookexit1 | cp35 (d4b3) | cp35 | 0 | no |
| bookexit2 | cp-15 (b1c3) | cp-15 | 0 | no |
| krk | mate3 (e2f3) | mate3 | mate preserved | no |
| pawn_endgame | cp95 (e2e3) | cp95 | 0 | no |
| tactical | cp5 (b1c3) | cp5 | 0 | no |

**No position with |delta| > 100cp; zero bestmove flips; mate scores
preserved.** The canonical suite is almost entirely balanced
material, so the gate keeps it closed — as designed. Node counts
shift by <0.1% on every position EXCEPT krk (15438→14364, −7.0%,
disclosed in §4 — review D.5 caught my earlier "<0.1%" overgeneralization;
scores and bestmoves are unchanged everywhere).

Supplementary sweep on imbalanced endgames (custom FEN list, same
UCI driver, depth 6) — this is where the term fires:

| position | reference | E5-c | delta | flip |
|---|---|---|---|---|
| krk_oracle | mate3 (e2f3) | mate3 (e2f3) | mate preserved | no |
| krvk_central | cp506 | cp536 | +30 | no |
| krvk_corner | cp506 | cp532 | +26 | yes (e1f1→a1b1) |
| kqvk | cp909 | cp939 | +30 | yes (d1d5→d1d6) |
| krvkp | cp499 | cp521 | +22 | no |
| krpvk | cp629 | cp649 | +20 | no |
| kpppvk | cp330 | cp343 | +13 | yes (e1e2→e1d2) |
| knpvk | cp461 | cp481 | +20 | yes (e1f1→e1e2) |
| kqvkp | cp909 | cp935 | +26 | no |
| krvkr_equal (root) | cp504 | cp524 | +20 | no |
| stalemate_oracle | cp0 (e6f7) | cp0 (e6f7) | 0 | no |
| kqkr | mate2 (a1a7) | mate2 (a1a7) | mate preserved | no |
| black_winning | cp909 | cp936 | +27 | yes (c8f5→c8c2) |

Notes:
- All deltas are +13..+30 cp in FAVOR of the winning side; none
  exceeds 100 cp; no flip changes the sign of the score or the
  winning side. The flips are the intended effect (in won endgames
  the term reorders candidate moves toward king activity).
- `krvkr_equal` has an equal-material ROOT (static eval pinned at 0,
  see §3) but its depth-6 lines reach rook-won positions where the
  gate opens — the +20 is the term working inside the tree, not a
  gate leak.
- The stalemate oracle is byte-identical INCLUDING node counts
  (258/974/2568 at d4/d6/d8): every line of that position stays
  within ±200 cp of material, so the gate never opens — direct
  evidence the guard holds under search.

## 3. Tests (src/main.rs, `cargo test --release`)

> **ADDENDUM §10 (review fix):** five pins in the table below were
> revised again by the dead-draw gate exclusions (N/B rows, black N
> mirror, bishop_pair lone, promotion c8=N) and one test was added —
> see §10 for the corrected values. Test count is now **144 + 4**.

**143 + 4 pass** (baseline was 139 + 4; +4 new tests), **6 ignored
slow perft tests also pass when run with `--ignored` in release**,
**clippy --release --all-targets clean** (0 warnings, verified after
`cargo clean`).

New tests:
- `test_eval_mopup_gate` — the critical guard: bare kings in opposite
  corners → 0; equal-rook endgame with imbalanced kings → 0; +200 cp
  (two pawns) → 215 exactly (gate closed); +300 cp (three pawns) →
  341 (gate opens; pins the `>=` boundary — a threshold of 301 or 200
  both fail this test); black mirror → −341.
- `test_eval_mopup_edge_corner_and_proximity` — hand-computed pins on
  KRK-like FENs (no pawns, so pure mop-up): losing king e8 → 525
  (CMD 3, MD 7 → +25 over base 500); losing king a8 → 529 (CMD 6,
  MD 11 → +33 over base 496); losing king a7 → 525 (CMD 5, MD 10 →
  +29 over the SAME base 496 — black king table value identical on
  a8/a7, so the +4 difference is pure mop-up and the corner is
  preferred). Winning-king proximity gradient with identical base
  496: K e1/e2/d2/c2 (MD 11/10/9/8) → 529/530/532/533, strictly
  increasing.
- `test_eval_mopup_tropism` — hand-computed: K e1 far from own pawn
  e4 → 636 (mop-up 25 − tropism 3·6·3/6 = 9, net +16 over base 620);
  K e2 near it → 640 (penalty 6, mop-up 26, net +20 over the same
  base); enemy-pawn class: black pawn d5 at distance 5 → 390
  (penalty 3·3·5/3 = 15, net +10 over base 380).
- `test_eval_mopup_mirror_symmetry` — 6 FENs where the term fires
  (both colors winning, own/enemy/degenerate tropism classes, plus a
  gate-closed control) must negate exactly under the color mirror.

Existing pins UPDATED (scores change — that is the point); every new
value hand-computed in the test comments and cross-checked against
the binary's `--eval` mode:

| test | FEN (case) | old | new | why |
|---|---|---|---|---|
| material | KR vs K, kings e1/e8 | 500 | 525 | +25 mop-up (CMD 3, MD 7) |
| piece_values | N/B/R/Q b3/d1 cases | 325/340/505/905 | 350/365/530/930 | +25 mop-up each (lead ≥ 300) |
| piece_values | black N mirror | −325 | −350 | mirror |
| piece_values | P b3 / P a2 | 95 / 105 | unchanged | +100 < 300: gate closed |
| promotion | after c8=Q / c8=N | 908 / 296 | 947 / 335 | +39 mop-up (LK a1 CMD 6, MD 7) |
| promotion | black c1=Q mirror | −908 | −947 | mirror |
| promotion | before promoting (±150) | unchanged | unchanged | ±100 < 300: gate closed |
| turn_independence | N d5 + P e4, both turns | 460 | 476 | mop-up 25 − tropism 9 = +16 |
| bishop_pair | pair / lone / 3 bishops / pair-vs-lone | 660/310/990/350 | 685/335/1015/375 | +25 mop-up each |
| bishop_pair | black pair mirror | −660 | −685 | mirror |
| bishop_pair | 2v2 pairs | 0 | unchanged | equal material: gate closed |
| king_taper_cap_boundary | Q+3R vs K | 2435 | 2457 | +22 mop-up (CMD 3, MD 9) |

Unchanged and verified: startpos 0, 1.e4 40 / 1...e5 0, capture pins
(±100 material), en-passant pins, castling pins, all king-taper pins
(bare-king and equal-material FENs never open the gate), Ruy Lopez
15, kingless FENs (1000 / −19500 — term skipped without a king, no
panic), and ALL search tests (mate-in-one/two, deep mate, quiescence
score-0 pin, stalemate-at-horizon, startpos depth-3 = 50, node-count
bound < 1000).

## 4. Oracles (UCI sleep pattern, ref vs E5-c)

`{ printf 'uci\nisready\nposition fen <FEN>\ngo depth <D>\n'; sleep 5;
printf 'quit\n'; } | <binary> | grep -E '^info depth|^bestmove'`

| oracle | depth | reference | E5-c |
|---|---|---|---|
| KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1` | 5 / 6 / 7 | mate3 e2f3, 15438 nodes (stops at d5) | **mate3 e2f3**, 14364 nodes (stops at d5) |
| stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` | 4 / 6 / 8 | cp0 e6f7 (Kf7!), 258/974/2568 nodes | **byte-identical** (same nodes) |

Mate scores preserved; the KRK bestmove is unchanged; the stalemate
oracle is completely untouched (gate closed on every line).

## 5. Self-play vs greedy

`tools/match.py --opponent greedy --games 8 --movetime 100 --seed 42`:

| engine | result |
|---|---|
| reference (main 3c102ad) | 8W 0D 0L (100%) |
| E5-c (this diff) | **8W 0D 0L (100%)** — all checkmates, 13–57 plies, no errors |

Must-not-lose satisfied; identical to baseline.

## 6. Eval cost

`--eval` throughput A/B, 2M positions, endgame-heavy mix (60% of
positions have the gate OPEN — the worst case), output to /dev/null:
reference 2.18s / 2.07s vs E5-c 2.44s / 2.21s → ≈ +9% on the eval
path including FEN-parse/print I/O (which dominates — review E flag:
the eval-function-only slowdown is larger than this headline; the
always-on cost is one extra 64-square scan per eval,
`material_balance`, which runs before the gate check). The gate-closed
path costs that one scan; the gate-open path adds two more (plus the
§10 dead-draw exclusion scans, gate-open only). Canonical-bench node
counts changed <0.1% except krk (−7.0%, §4). No nps regression of
concern observed (single-run nps on this machine varies ±40% — review
E recommends a repeated nps A/B on pookie).

## 7. Problems / notes / gene sweep plan

- **The local bench cannot measure the pre-registered MAE target.**
  Local evidence is: clean tests, clean clippy, no wild score swings
  (max +30 cp), no sign flips, oracles preserved, self-play no
  regression. The endgame-bucket −3% / full-dev +0.5% / equal-bucket
  +2% screen is PENDING on pookie.
- **Known risk for the pookie screen:** the gate is material-based,
  but the equal bucket is label-based (|lichess label| < 100). A
  position can be material-up ≥300 cp yet drawn/label≈0 (fortress,
  insufficient mating material like KN vs K, or a lost position
  mislabeled by material). There the term adds up to ~+49 cp to the
  nominal winner and could grow equal-bucket MAE. Mitigations if the
  screen regresses, in order: (1) raise the threshold gene 300→500
  (only rook+ leads fire; KN-vs-K and minor-up cases stay closed);
  (2) add the classic "defender has no pawns OR no mating material"
  condition; (3) halve w1/w2 (47/16 → 24/8).
- **Gene sweep status:** the pre-registered start genes (w1=4.7,
  w2=1.6, threshold 300, tropism 3 cp/unit, classes 6:3:2) are LEFT
  IN THE DIFF. A local sweep provides no decision signal (the bench
  has no MAE labels and self-play vs greedy saturates at 8/8 for any
  sane variant), so per the experiment rules the sweep is deferred to
  the pookie screen: if the target is missed, try threshold 500, then
  w1/w2 halved, then tropism 3→2, reporting all results. (Rule 4:
  variants that miss the target get 1-2 other gene values — this
  can only execute once the pookie MAE exists.)
- Tropism class approximation (own-most-advanced / enemy-nearest /
  own-rest for 6:3:2) is the main interpretation choice; the E4
  research's literal classes (passed/backward/remaining) need the
  passed-pawn detection E5-a is adding — at merge time, consider
  re-basing the tropism classes on E5-a's `is_passed_pawn`.
- Eval remains turn-independent (pinned) and mirror-symmetric
  (pinned); no bitboards, no allocations, no panics introduced.

## 8. Recommendation vs the pre-registered target

**Local verdict: KEEP candidate — clean implementation, all local
guards green.** The pre-registered target (endgame-bucket static MAE
−3%, full dev within +0.5%, equal bucket within +2%) is **PENDING
the pookie screen by the main agent**; nothing local can confirm or
refute it. Recommend screening the diff as left (start genes). If
the equal bucket regresses, the threshold gene (300→500) is the
first lever, per §7. Ship rule reminder: an eval edit stays only if
held-out MAE improves AND slow-loop winrate does not regress.

## 9. Merge-conflict cross-read (sibling E5 worktrees)

Cross-checked 2026-12-31 (late, then re-checked after the §10 review
fix): **both e5a's and e5b's E5-LOG.md now exist and were read**
(e5b's appeared at 21:40, after my first write — review D.5 caught
the staleness). e5b's log already anticipates the e5c interaction
post-merge (their scale-0 zeroes my mop-up on the drawn signatures).

| worktree | files touched | term |
|---|---|---|
| e5a (passed pawns) | eval.rs +183/−17, main.rs +250/−18, E5-LOG.md | passer rank bonus tapered + king-distance + unstoppable +800 |
| e5b (drawish scales) | eval.rs +264/−9, main.rs +234/−12, E5-LOG.md | multiplicative scales on the whole eval (OCB 32/128, wrong-bishop 0, lone-minor/KNNvK 0, rook-vs-minor 64/128) |
| e5c (mine, mop-up) | eval.rs +301/−1, main.rs +275/−24 | gated mop-up + tropism + §10 dead-draw gate exclusions |

Expected conflict points when merging all three:
1. **`BasicEval::evaluate()` (src/eval.rs)** — all three edit the same
   function: e5a adds a passer branch inside the piece loop and
   appends its term; e5b wraps the total in `drawish_scale(...)`;
   mine appends `+ endgame_king_bonus(board)` to the final
   expression. Resolve by composing all terms deliberately.
2. **Taper plumbing** — e5a renamed `KING_TAPER_CAP` →
   `PHASE_TAPER_CAP` and generalized `tapered_king_value` into
   `tapered_value()`. My eval.rs additions don't touch the plumbing,
   but my main.rs cap-boundary test comment still says
   `KING_TAPER_CAP` (textual conflict with e5a's rename).
3. **Helper definitions in eval.rs** — e5a and e5b BOTH add a
   `chebyshev(a, b)` helper (name clash between siblings); I add
   `manhattan_distance` / `center_manhattan_distance` /
   `material_balance` in the same region (after
   `bishop_pair_bonus`). e5b also adds a `SideCensus` material
   census that overlaps semantically with my `material_balance` —
   dedup at merge time.
4. **src/main.rs test pins (e5a × e5c)** — we updated overlapping
   tests: `test_eval_piece_values` (e5a changed the P rows
   95→121/105→125; I changed the N/B/R/Q rows and left the P rows —
   same array), `test_eval_promotion` (e5a changed the
   before-promotion pins 150→1090; I changed the after-promotion
   pins 908→947 — same function). e5a also appended FENs to the
   shared `test_eval_mirror_symmetry` array; I added a separate
   `test_eval_mopup_mirror_symmetry` instead (no array conflict).
5. **SEMANTIC interaction (no textual conflict, easy to miss):**
   every pinned value in all three worktrees was computed against
   the BASE eval with the other two terms absent. After merging,
   terms compose: e5b's scales multiply my mop-up bonus (it is part
   of the raw score) — on the dead-draw families (lone minor/KNNvK,
   wrong-bishop+RP) e5b's scale-0 and my §10 gate exclusions now
   agree (both zero the term there; belt and suspenders, and e5b
   uses the same Chebyshev≤1 corner approximation I chose), while
   OCB/rook-vs-minor scales never co-occur with my gate open
   (balance < 300). **Mechanism correction (review D.5):** e5a's
   +800 unstoppable-passer bonus does NOT open my gate — the gate
   reads `material_balance` (piece values only), not the eval
   score; my term fires inside e5a's passer endgames only when
   piece material ≥ 300 independently. **All eval pins in main.rs
   must be recomputed after the merge**; per-worktree pins are not
   valid for the combined eval.

Nothing outside this worktree was touched; no commit, no push, no
ssh. Measurement scratch files lived in /tmp (ephemeral); the tables
above fully reconstruct them.

---

## 10. ADDENDUM — review fix (E5-REVIEW.md, verdict SCREEN WITH FIXES)

Reviewer: independent adversarial review, full report at
`E5-REVIEW.md` (untracked, left in place). All of its A-dimension
findings (pins hand-verified exact, mirror/turn/clock invariance,
panic-free edges, win-flip structurally safe) reproduced; this
addendum addresses its two MAJOR findings (B.1 gate fires on dead
draws, B.3 test gap) and its MINOR log inaccuracies (fixed in place
above: §1 |net| nit, §2 node-shift overgeneralization, §6 I/O
dilution note, §9 e5b-log staleness and the e5a-gate mechanism
correction, bishop_pair comment arithmetic).

### 10.1 The fix (src/eval.rs, `endgame_king_bonus`)

The material gate alone fires on positions that are drawn despite
the lead (a lone minor is ≥ 300 cp with N=320/B=330). Three
exclusions now close the gate on the dead-draw families, evaluated
only after the balance check passes (gate-open path only):

1. **`board.has_insufficient_material()`** (existing `pub(crate)`
   helper, board/mod.rs:524 — no visibility change): closes KvsK,
   KBvK, KNvK (the FIDE-dead cases; it returns false on any
   pawn/rook/queen and on ≥ 2 minors).
2. **`is_two_knights_vs_bare_king()`** (new, explicit): KNNvK cannot
   force mate — a dead draw in practice even though FIDE does not
   call it insufficient (mate is possible with help), so the helper
   deliberately does not cover it. Chosen over relying on E5-b's
   lone-minor scale-0 so E5-c is correct standalone (task
   preference); post-merge the two agree.
3. **`is_wrong_bishop_rook_pawn_draw()`** (new, explicit): one side
   has exactly a bishop + a rook pawn (a/h file) vs a lone king, the
   bishop's square color differs from the promotion square's, and
   the defending king is within Chebyshev ≤ 1 of the promotion
   square. Only the clear case is closed — correct-colored bishop,
   non-rook pawn, extra material, or a defender king still far from
   the corner all leave the gate open (pinned by controls). E5-b
   scales this family to 0 post-merge with the same Chebyshev≤1
   corner approximation; the gate check keeps E5-c correct
   standalone.

The pre-registered threshold gene (≥ 300 cp) is **unchanged**.

### 10.2 The fifth review counterexample — verified NOT a dead draw

The review's KR-vs-2P boundary FEN `8/8/8/8/8/5k2/5pp1/R3K3 w`
(balance exactly +300) was verified with python-chess: **White (the
material leader) is in check from the f2 pawn with only 2 legal
moves (Kd1, Kd2), and Black has 8 immediate promotions** (f1=Q,
g1=Q, …, several with check). It is a tactically LOST position for
the material leader, not a drawn one — its label is strongly
negative (|label| ≫ 100), so it does not sit in the label-based
equal bucket the guard protects. The gate therefore still fires on
it (static 204 → 225; under depth-6 search the term follows
material inside the tree and ends up helping the true winner,
−879 → −906). Closing it would require deviating from the
pre-registered ≥ 300 gene (threshold 320 / strict >) based on a
false premise, with collateral on genuinely-won exactly-300
balances (3-pawns-up, Q-vs-R+P) — flagged to the main agent for
decision rather than done unilaterally. The other four families
are genuine dead draws and are closed.

### 10.3 New test — `test_eval_mopup_dead_draw_cohort`

Drawn-but-material-up cohort (all bit-identical to the pre-E5-c
baseline after the fix, hand-computed and binary-verified, mirrors
negate exactly):

| FEN | family | baseline = fixed | E5-c v1 (wrong) |
|---|---|---|---|
| `4k3/8/8/8/8/1B6/8/4K3 w` | KBvK | **340** | 365 |
| `k7/8/8/8/8/8/8/2B1K3 w` | KBvK corner | **318** | 351 |
| `4k3/8/8/8/8/1N6/8/4K3 w` | KNvK | **325** | 350 |
| `4k3/8/8/8/8/8/2N1N3/4K3 w` | KNNvK | **645** | 670 |
| `k7/P7/8/1K6/8/8/8/2B5 w` | wrong-bishop+RP | **463** | 498 |

Controls proving the exclusions are specific, not blanket (gate
still opens): KBBvK 685 (two bishops mate), KRvK 525, correct-colored
bishop+RP `k7/P7/8/1K6/8/3B4/8/8 w` = 518 (base 483 + mop-up 44 −
tropism 9), KNNvsK+P `4k3/8/8/8/8/2p5/2N1N3/4K3 w` = 538 (base 525 +
mop-up 25 − tropism 12; defender pawn means not a bare-king draw).

### 10.4 Pins revised by the fix (hand-computed, binary-verified)

| test | case | E5-c v1 | fixed (= baseline) | why |
|---|---|---|---|---|
| piece_values | N b3 | 350 | **325** | KNvK dead draw → gate closed |
| piece_values | B b3 | 365 | **340** | KBvK dead draw → gate closed |
| piece_values | black N mirror | −350 | **−325** | mirror |
| bishop_pair | lone bishop | 335 | **310** | KBvK dead draw → gate closed |
| promotion | after c8=N | 335 | **296** | KNvK after promotion → gate closed |

All other pins unchanged (verified): R/Q rows 530/930, c8=Q 947,
pair 685 / 3 bishops 1015 / pair-vs-lone 375 (KBBvK(K) can mate),
cap boundary 2457, turn-independence 476, gate pins 215/341/−341,
all edge/corner/proximity/tropism pins, KRK oracle static 540.

### 10.5 Re-verification after the fix

- `cargo test --release`: **144 + 4 pass** (was 143 + 4; +1 cohort
  test), 6 ignored perft tests pass with `--ignored`;
  `cargo clippy --release --all-targets`: **0 warnings**.
- Canonical bench d6 vs reference: **identical scores, bestmoves and
  node counts to the pre-fix E5-c build** (the exclusions touch no
  visited node there); still no |delta| > 100 cp, no flips vs ref.
- Supplementary sweep: dead-draw cohort now **delta 0 vs reference**
  under search too (KNNvK 672→672, was 672→697; wrong-bishop
  489→489, was 489→514; KBvK/KNvK cp0 both); controls still fire
  (KBBvK +22); all pre-existing sweep rows unchanged.
- Oracles (UCI sleep pattern): KRK **mate3 e2f3** preserved
  (14364 nodes); stalemate oracle **byte-identical** (cp0 e6f7,
  258/974/2568 nodes).
- Self-play vs greedy: **8W 0D 0L** (reference also 8W 0D 0L).
- Eval cost: exclusions run only on the gate-open path (after the
  balance check); gate-closed path unchanged (one scan).

### 10.6 Updated recommendation

**KEEP candidate, strengthened:** the label-based equal-bucket guard
is now enforced by construction on all verified dead-draw families,
not just material-equal positions. The pre-registered MAE target
remains **PENDING the pookie screen**. Residual known gap (disclosed,
not fixed unilaterally): the KR-vs-2P boundary FEN (§10.2) — main
agent to decide whether the exactly-300 boundary semantics should
change; pookie cohort report §F.3 of the review quantifies any
residual phantom on label-~0 positions.
