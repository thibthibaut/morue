# E5-b LOG — Drawish endgame scale factors (OCB, wrong-colored bishop + rook pawn, lone-minor/KNNvK, rook-vs-minor)

- Date: 2026-12-31 (local, Apple Silicon; NO pookie/ssh use — rule 1 respected)
- Worktree: `/Users/thibaut/ws/morue-e5b`, branch `e5-b`, base `3c102ad`
  (= main pre-E5, same commit as BASELINE_E5.md reference)
- Diff left UNCOMMITTED (rule 2): `src/eval.rs` +264/−9, `src/main.rs` +234/−12
  (498 insertions, 21 deletions total), plus this new untracked `E5-LOG.md`
  and two untracked local helper scripts (`tools/e5b_reference.py`,
  `tools/e5b_oracles.py` — measurement scratch, not part of the experiment).
- Pre-registration: `BASELINE_E5.md` §E5-b — **the file was NOT present in
  this worktree** (only `BASELINE_E3.md`/`BASELINE_E4.md` were); it was read
  read-only from `/Users/thibaut/ws/morue/BASELINE_E5.md`. Nothing outside
  this worktree was modified.
- **Target (pre-registered, FIXED): equal-position bucket (|label|<100)
  static MAE −3% or more; full dev MAE within +0.5%; endgame bucket no
  regression >+2%.** CRITICAL guard: scales must never flip a clear win
  (a >300cp winning position stays >100cp after scaling) + exact mirror
  symmetry. **The MAE screen runs LATER on pookie by the main agent — it is
  PENDING and no local result below substitutes for it.**
- Idea source: `experiments/e4/e4-research-eval.md` §1.14 (SF-classic
  `endgame.cpp`/`evaluate.cpp`, Crafty `evaluate.c`; OCB 8–50/128,
  wrong-bishop+RP → 0, Uri's rule, KR-vs-minor drawish).

## 1. What was implemented (src/eval.rs)

Four drawish material signatures scale the **whole** White-perspective eval
 multiplicatively toward 0: `eval = raw * scale / 128` (128 = untouched,
0 = scored as a draw). A one-pass material census (`SideCensus`, built in
the existing piece loop — no extra board scan, no allocation) feeds four
small predicate functions; the applicable scales are combined with `min`
(the signatures are mutually exclusive by construction; `min` is defensive).

| signature | gate (all must hold) | gene (left in diff) |
|---|---|---|
| **OCB** opposite-colored bishops | exactly 1 bishop each, opposite square colors, no N/R/Q on either side, \|pawn diff\| ≤ 1, \|raw\| ≤ `OCB_MAX_RAW` = 300 | `OCB_SCALE` = **32**/128 (sweep 8/16/32/50) |
| **Wrong-colored bishop + rook pawn** | strong side K+B+exactly 1 pawn nothing else; weak side lone king; pawn on a/h file; bishop square color ≠ promotion-square color (a bishop never changes color, so it can never control the promo square); lone king within Chebyshev ≤ 1 of the promo square (the corner fortress) | `WRONG_BISHOP_SCALE` = **0** |
| **Lone minor / KNN vs lone king** | weak side lone king; strong side K + minors only, no pawns; minors == 1 (KBvK/KNvK) or exactly two knights (KNNvK cannot force mate) | `LONE_MINOR_SCALE` = **0** |
| **Rook vs single minor** (optional term) | one side K+R only, other side K + exactly 1 minor, no pawns anywhere | `ROOK_VS_MINOR_SCALE` = **64**/128 |

Design points (why):

- **Application point**: after material + PST + bishop-pair, on the total
  (`raw * drawish_scale(...) / SCALE_ONE`), per the pre-registration
  ("scales multiply the whole eval").
- **Exact mirror symmetry**: every gate is symmetric in the two sides or
  uses color-agnostic square arithmetic (a vertical mirror flips both
  bishops' square colors, so opposite-ness is invariant; Chebyshev
  distances are invariant). The factor is therefore mirror-invariant, and
  because Rust integer division truncates toward zero,
  `scale * (−raw) / 128 == −(scale * raw / 128)` exactly. Pinned by
  `test_eval_e5b_mirror_symmetry` (16 FENs) and empirically by fuzz
  (§3). Turn-independence is preserved (no gate reads the side to move;
  pinned by `test_eval_e5b_turn_independence`).
- **Win guard made structural**: (a) OCB scaling cannot fire above
  `OCB_MAX_RAW` = 300cp raw or with a ≥2-pawn edge, so it cannot touch a
  clear win; (b) the wrong-bishop and lone-minor signatures only fire on
  positions that are theoretical draws — no win exists in them — and
  their winning counterparts (king out of the corner, right-colored
  bishop, non-rook pawn, two bishops, bishop+knight) fail the gate and
  keep their full score; (c) rook-vs-minor material bounds |raw| below
  ~280cp, so that scale cannot fire on a >300cp position either. Pinned
  by `test_eval_e5b_win_guard` (7 clear-win FENs asserted unscaled and
  >100cp, plus their drawish counterparts asserted scaled).
- **Eval-level only**: `is_draw`/`has_insufficient_material` in the
  search are untouched. KBvK/KNvK never reach the eval inside search
  (rule-based draw fires first), so their scale changes only the static
  eval (the pookie MAE path); KNNvK, wrong-bishop, OCB and KRvMinor do
  reach the eval in search — intended behavior change.
- Deliberate simplifications (documented in code): wrong-bishop uses the
  corner fortress (Chebyshev ≤ 1) instead of Uri's full rule (tempo +
  strong-king distance) — the eval must stay turn-independent, and the
  corner rule is the sound core of the draw; OCB uses a single gene
  instead of SF's pawn-count tiering — the \|raw\| ≤ 300 and pawn-diff
  gates reproduce the tiering emergently (up-many-pawns OCB is a clear
  win and stays unscaled).

## 2. Tests (src/main.rs, `cargo test --release`)

**146 + 4 pass** (baseline was 139 + 4; +7 new tests, 3 existing tests
updated), **clippy `--release --all-targets` clean (0 warnings)**,
6 slow perft tests ignored as usual.

New tests: `test_eval_e5b_ocb_scale` (fires / same-color control /
pawn-edge gate / raw-score gate), `test_eval_e5b_wrong_bishop` (draw
both colors / king-out / right-color / b-pawn controls),
`test_eval_e5b_lone_minor` (KBvK, KNvK, KNNvK → 0; KBBvK stays 680;
KvK keeps the king table), `test_eval_e5b_rook_vs_minor` (KRvKB 80,
KRvKN 82, pawn-broken 55, KRvK stays 500), `test_eval_e5b_win_guard`
(the pre-registered guard, both directions), `test_eval_e5b_mirror_symmetry`,
`test_eval_e5b_turn_independence`. All pinned values cross-checked
against an independent Python reference and the release binary
(`tools/e5b_reference.py`, untracked helper that parses the PST tables
and genes straight from `src/eval.rs` and reimplements the eval).

Existing pins UPDATED (scores change — that is the point); each new
value hand-derived in the test comments and cross-checked against
`--eval`:

| test | case | old | new | why |
|---|---|---|---|---|
| piece_values | N b3 vs bare king | 325 | 220 | FEN gained a black pawn a7 (lone minor vs bare king is now scaled to 0); 325 − 105 |
| piece_values | B b3 vs bare king | 340 | 235 | same, 340 − 105 |
| piece_values | black N b6 mirror | −325 | −220 | same, white pawn a2 added |
| promotion | after c8=N | 296 | 0 | lands in KNvK, a dead draw the lone-minor scale zeroes; the phase-taper pin rides on the c8=Q case (908, unchanged) |
| bishop_pair | lone bishop vs bare king | 310 | 205 | FEN gained a black pawn a7; 310 − 105 |

All other existing pins verified unchanged (startpos, 1.e4, capture,
castling, en-passant, king-taper suite incl. the 64-square endgame
table pin, kingless FENs, turn-independence 460, Ruy Lopez, and ALL
search tests incl. mate-in-one/two, deep mate, stalemate-at-horizon,
startpos depth-3 = 50).

## 3. Local evidence vs the reference binary

Reference = `/Users/thibaut/ws/morue-main-ref/moruesec` (main `3c102ad`).

**Independent-reference fuzz** (`tools/e5b_reference.py`): Python
reimplementation vs the Rust binary on 3000 random sparse positions +
2400 targeted signature-family positions (OCB 221/600 fired, wrong-bishop
17/600, lone-minor 289/600) + 800 rook-vs-minor positions (548 fired) +
2000 more random positions on the final binary: **0 mismatches, 0
mirror-symmetry violations** (mirror checked through the binary itself).

**Static delta table** (`--eval` batch, 30 FENs: all signatures +
controls + bench/oracle positions) — only signature positions move;
every control is delta 0:

| FEN (signature) | ref | E5-b | delta |
|---|---|---|---|
| OCB fires (raw 80) | 80 | 20 | −60 |
| OCB same-colored / pawn-edge / raw-gate (controls) | 75 / 220 / 335 / 400 | same | 0 |
| wrong-bishop draw (both colors) | ±439 | 0 | ∓439 |
| wrong-bishop win / right-color / b-pawn (controls) | 439 / 429 / 427 | same | 0 |
| KBvK / KNvK / KNNvK | 320 / 280 / 570 | 0 / 0 / 0 | −320 / −280 / −570 |
| KBBvK (control, real win) | 680 | 680 | 0 |
| KRvKB / KRvKN | 160 / 165 | 80 / 82 | −80 / −83 |
| KRvK, KPvK, KvK, startpos, kiwipete, perft-3, both oracles (controls) | — | — | 0 |
| c8=N promotion (KNvK) | 296 | 0 | −296 |

**Fixed-depth bench** (`tools/search_eval.py bench --depth 6`, final
binary vs reference): **byte-identical on all 7 positions** (scores,
depths, node counts, bestmoves — only nps/time noise). No bench
position reaches a scaled signature within depth 6, so this is a
no-wild-swings guard, not a measurement of the term; the search-level
table below is where the term shows up.

**Search-level deltas + oracles** (UCI, `tools/e5b_oracles.py`, depth 6,
both binaries; flags = |delta|>100cp or bestmove flip):

| position | ref | E5-b | delta | bestmove | classification |
|---|---|---|---|---|---|
| KRK oracle | mate3 e2f3 | mate3 e2f3 | — | same | **oracle preserved** |
| stalemate oracle | cp0 e6f7 | cp0 e6f7 | 0 | same | **oracle preserved** |
| ocb_fire | cp117 | cp29 | −88 | same | intended (drawish) |
| ocb_clear_win | cp387 | cp387 | 0 | same | guard ✓ unscaled |
| wb_draw | cp491 | cp120 | −371 | same | intended (drawish) — see note |
| wb_win | cp1205 | cp1205 | 0 | same | guard ✓ unscaled |
| knnvk | cp672 | cp0 | −672 | flip b1c3→a1a2 | intended (theoretical draw; all moves equal → first move) |
| kbbvk | cp720 | cp720 | 0 | same | guard ✓ unscaled |
| krvkb | cp163 | cp81 | −82 | same | intended (drawish) |
| krvk / kpvk | cp506 / cp95 | same | 0 | same | guard ✓ unscaled |

3 flagged cells, all on drawish signatures, all intended; **zero flags
on any clear-win or oracle position**. Note on `wb_draw` cp120 (not 0):
at depth 6 the search finds a bishop sacrifice (3.Ba7! Kxa7) that exits
the scaled KBPvK signature into KPvK (rook pawn vs king), whose static
eval is +120 — KPK draw knowledge is out of E5-b scope (the reference
scores the same root +491). Depths 1–5 all score cp0; the bestmove is
unchanged. The scale did its job on every KBPvK node; the residual is
the next term's territory (KPK heuristics/bitbase, E4 §1.14/§KPK).

**Self-play vs greedy** (`tools/match.py --opponent greedy --games 8
--movetime 100 --seed 42`): **8W 0D 0L (100%)**, all checkmates, no
errors — must-not-lose satisfied, identical to the reference baseline.

## 4. Gene sweep (local numbers; MAE decision pending pookie)

The pre-registered OCB sweep 8/16/32/50 was run locally at 8, 32, 50
(WB=0, LM=0, RvM=64 fixed). Local metrics cannot measure the MAE target,
so the sweep records sanity evidence per gene:

| gene | OCB static (raw 80) | ocb_fire search d6 | self-play vs greedy | oracles | unscaled positions | unit tests |
|---|---|---|---|---|---|---|
| 8 | 5 | cp7 (−110 vs ref) | 8W 0D 0L | preserved | identical to ref | 144 pass, 2 gene-pinned fail* |
| **32 (LEFT IN DIFF)** | **20** | **cp29 (−88)** | **8W 0D 0L** | **preserved** | **identical** | **146+4 pass** |
| 50 | 31 | cp45 (−72) | 8W 0D 0L | preserved | identical | 144 pass, 2 gene-pinned fail* |

\* the only gene-dependent pins are the two `ocb_fire` assertions
(20 = 80·32/128); they fail by design at other genes and pass at 32.
Bench d6 is byte-identical to the reference at every gene (no bench
position reaches an OCB signature within depth 6).

**Recommendation: keep OCB_SCALE = 32** (middle of the pre-registered
range, SF-classic "more material" value; all pins written for it). If
the pookie equal-bucket target is missed, the levers in order: OCB 32→8
(stronger drawish pull) or →50 (milder); `ROOK_VS_MINOR_SCALE` 64→32 or
→128 (off); wrong-bishop corner distance 1→2 with Uri's-rule tempo
refinement (needs care to stay turn-independent). Report all results.

## 5. Problems / notes

- The local bench cannot measure the pre-registered MAE target (no
  labels locally; dataset lives on pookie). Local evidence is: clean
  tests, clean clippy, independent-reference fuzz with zero mismatches,
  no wild swings on clear wins, oracles preserved, self-play no
  regression.
- `BASELINE_E5.md` was absent from this worktree (read from the main
  worktree, read-only) — same situation siblings e5a/e4x reported.
- The wrong-bishop gate deliberately does not implement Uri's full rule
  (tempo + strong-king distance): the eval is pinned turn-independent,
  and the corner fortress (Chebyshev ≤ 1) is the sound core; positions
  where the defender king is 2 squares out but still draws in practice
  remain unscaled (conservative direction: under-scaling, never
  flattening a win).
- OCB scale has a hard cliff at |raw| = 300 (scale 32/128 just below,
  none at/above) — SF-classic scale factors are similarly discontinuous
  by material key; accepted and documented, visible in the static table
  (raw 335 unscaled vs raw 80 → 20).
- Eval cost: the census rides the existing piece loop (no extra scan);
  the four predicates are a handful of integer comparisons on rare
  endgame signatures. No nps regression of concern (bench nps within
  run-to-run noise, ±6% on this machine).
- Helper scripts `tools/e5b_reference.py` / `tools/e5b_oracles.py` are
  untracked local measurement scratch (they import
  `/Users/thibaut/ws/morue/tools/search_eval.py` read-only); delete
  before archiving if unwanted.

## 6. Recommendation vs the pre-registered target

**Local verdict: KEEP candidate — clean implementation, all local
guards green** (win guard structural + pinned, mirror symmetry exact +
fuzz-verified, oracles preserved, self-play 8-0, no unintended static or
search deltas). The pre-registered target (equal-bucket static MAE −3%,
full dev within +0.5%, endgame bucket within +2%) is **PENDING the
pookie screen by the main agent**; nothing local can confirm or refute
it. Screen the diff as left (OCB 32, WB 0, LM 0, RvM 64); gene levers
per §4 if the target is missed. Ship rule reminder: an eval edit stays
only if held-out MAE improves AND slow-loop winrate does not regress.

## 7. Merge-conflict cross-read (sibling E5 logs, read 2026-12-31 ~21:40)

Both sibling logs now exist and were read in full
(`/Users/thibaut/ws/morue-e5a/E5-LOG.md`,
`/Users/thibaut/ws/morue-e5c/E5-LOG.md`). All three worktrees edit
`src/eval.rs` **and** `src/main.rs` (e5a's log says "e5b does not touch
main.rs" — that was already incorrect at their write time; flagging for
the main agent).

| worktree | files touched | term |
|---|---|---|
| e5a (passed pawns) | eval.rs +183/−17, main.rs +250/−18 | tapered passer rank bonus + king-distance + unstoppable +800; renamed `KING_TAPER_CAP`→`PHASE_TAPER_CAP`, generalized `tapered_value()` |
| **e5b (mine, drawish scales)** | **eval.rs +264/−9, main.rs +234/−12** | multiplicative `drawish_scale` on the whole eval + `SideCensus` |
| e5c (mop-up + tropism) | eval.rs +200/−1, main.rs +194/−27 | gated `endgame_king_bonus` (≥300cp material lead) + `material_balance` |

Expected conflict points when merging all three:

1. **`BasicEval::evaluate()` (eval.rs)** — all three rewrite the same
   function: e5a adds passer terms in the piece loop, e5c appends
   `+ endgame_king_bonus(board)`, mine wraps the total in
   `raw * drawish_scale(...) / SCALE_ONE` and replaces the bishop
   counters with `SideCensus`. Resolve by composing deliberately:
   raw = material + PST + pair + passers + mop-up, then scale.
2. **Helper name clashes (eval.rs)**: all three add a `chebyshev(a, b)`
   helper (e5a, e5b/mine, and e5c uses Manhattan variants) — dedup to
   one shared helper; my `SideCensus` overlaps semantically with e5c's
   `material_balance` (dedup at merge, per e5c's own note).
3. **Taper plumbing**: e5a renamed `KING_TAPER_CAP`→`PHASE_TAPER_CAP`
   and refactored `tapered_king_value`→`tapered_value()`; my diff doesn't
   touch those lines but my main.rs comments/tests reference
   `KING_TAPER_CAP` (textual conflicts in comments).
4. **main.rs test pins — direct textual overlaps**:
   - `test_eval_piece_values`: e5a changed the P rows (95→121,
     105→125), e5c changed the N/B/R/Q rows (325/340/505/905→+25 each),
     **I changed the N/B rows and the black-N row** (added defender
     pawns) — same `cases` array, three-way conflict.
   - `test_eval_promotion`: e5a changed the before-promotion pins
     (150→1090), e5c changed after-promotion (908→947, 296→335),
     **I changed c8=N 296→0** — same function, three-way conflict.
   - `test_eval_bishop_pair`: e5c changed lone-bishop 310→335 and the
     pair pins (+25 each); **I changed the lone-bishop case to a new
     FEN (205)** — same lines.
   - `test_eval_material` (KRvK 500): untouched by me, changed by e5c
     (→525); my new tests pin KRvK = 500 in two places
     (`test_eval_e5b_rook_vs_minor`, `test_eval_e5b_win_guard`).
   - e5a appended FENs to the shared `test_eval_mirror_symmetry` array;
     I added a separate `test_eval_e5b_mirror_symmetry` (no array
     conflict, same pattern as e5c).
5. **SEMANTIC interactions (no textual conflict, easy to miss) — all
   eval pins in all three worktrees were computed against the base eval
   with the other two terms absent and MUST be recomputed after merge**:
   - My scales multiply the whole raw, so they also scale e5a's passer
     bonuses and e5c's mop-up bonus (e.g., post-merge KNNvK =
     (570 + mop-up) × 0/128 = 0 — my scale correctly zeroes e5c's
     mop-up on drawn signatures; e5c's KNNvK-adjacent pins become
     invalid).
   - My pins that e5c's term shifts post-merge: KRvK 500→~525 (mop-up
     fires, my scale doesn't), KBBvK 680→~685, wb_win 439→~470,
     wb_right_color/wb_b_pawn similarly; my defender-pawn FENs
     (piece_values N/B rows, bishop_pair lone) have material balance
     220–235 < e5c's 300 gate, so those pins survive e5c but shift
     under e5a's passer term (the defender pawn a7 is itself a passed
     pawn once white has no pawns).
   - e5a's unstoppable +800 cannot fire inside my wrong-bishop corner
     positions (defending king on the promo square fails the race
     math), so the wrong-bishop draw pins survive e5a; OCB positions
     with passers will shift.
   - e5c's gate (≥300cp material lead) is closed on all my OCB-gated
     positions (pawn diff ≤ 1) — no interaction there.

Nothing outside this worktree was touched; no commit, no push, no ssh.
Measurement scratch lived in /tmp (ephemeral); the tables above plus
the two untracked helper scripts fully reconstruct it.

---

# ADDENDUM (2026-12-31, later same day) — Response to E5-REVIEW.md

Reviewer verdict: **SCREEN WITH FIXES** (MAJOR-1 OCB imminent-promotion hole,
MAJOR-2 merge-order trap, MAJOR-3 circular win-guard tests; plus MINOR/NIT
items). Full report: `E5-REVIEW.md` (untracked, in this worktree). This
addendum records the fixes, the re-run audits, and the merge requirements.
The original §1 claim "the win guard is structural … so it cannot touch a
clear win" was **overclaimed** — the reviewer refuted it with a quantified
counterexample family; the corrected claim is in `src/eval.rs`'s updated
win-guard comment and below. Diff is now `src/eval.rs` +286/−9,
`src/main.rs` +327/−12 (was +264/−9, +234/−12).

## A1. MAJOR-1 FIX — OCB gate now excludes imminent promotions

**Change** (`src/eval.rs`): `SideCensus` gained an `imminent_promotion`
flag, set in `count()` when a pawn stands on its pre-promotion rank
(`square / 8 == color.pawn_promotion_rank()` — White's 7th, Black's 2nd,
reusing the existing `Color::pawn_promotion_rank()` plumbing).
`opposite_bishops_scale` returns `SCALE_ONE` when either side has the flag.
Rationale (in the code comment): an about-to-queen pawn is a win regardless
of bishop colors, and the raw score prices it at only ~150cp — far below
`OCB_MAX_RAW` — so the raw gate alone cannot see this family. Over-exclusion
is the conservative direction.

**Deliberately NOT applied to the wrong-bishop gate**: there the corner
fortress holds at any pawn rank — the strong king can never defend the
promotion square while the lone king sits adjacent to it (defending it
requires standing next to the enemy king), so `a8=Q` is always met by
`Kxa8` and the position really is a draw. Excluding 7th-rank pawns there
would over-exclude the most classic wrong-bishop draws. Lone-minor and
rook-vs-minor signatures contain no pawns, so they are unaffected.

**Pinned tests added** (`src/main.rs`):
- `test_eval_e5b_ocb_imminent_promotion` — the review counterexample
  `3b3k/P7/8/8/8/8/8/1B4K1 w` (forced win in 1, `1.a8=Q!`, python-chess
  verified; raw 153) now evaluates **153** (pre-fix: 38), the b7 variant
  **153** (pre-fix 38), the black mirror **−153** (pre-fix −38); rank
  boundary both colors: White e6 (6th rank) still scales (raw 125 → 31),
  White e7 (7th) unscaled (150, pre-fix 37), Black e2 (2nd) unscaled
  (−150, pre-fix −37), Black e3 (3rd) still scales (raw −130 → −32).
- Raw-gate boundary pins added to `test_eval_e5b_ocb_scale`, isolated on
  FENs with no imminent pawns (both python-chess-legal): raw exactly **300**
  still scales (300·32/128 = **75**, FEN `3K4/3pp3/1PPPPPPP/pppB1pp1/8/3P4/8/b2k4`),
  raw **301** blocks (**301**, FEN `8/1p2p3/PPPPPPPP/pppB1pp1/8/8/8/bK1k4`).
  The gate is live post-fix (constructions with 8v7 pawns reach raw 331).
- Wrong-bishop corner-distance boundary pinned in
  `test_eval_e5b_wrong_bishop`: king b8 (Chebyshev 1) → 0, king c8
  (Chebyshev 2) → unscaled 440 — pins the `> 1` comparison (review MAJOR-3
  noted it was unpinned).
- Counterexample + boundary FENs added to `test_eval_e5b_mirror_symmetry`.

**Mutation check** (gate temporarily removed, suite re-run): exactly the two
new tests fail (`test_eval_e5b_ocb_imminent_promotion`,
`test_eval_e5b_win_guard_midrange`); all 7 pre-existing E5-b tests stay
green — empirical proof of the reviewer's MAJOR-3 point that the old suite
was blind to this hole. With the fix restored: all pass.

**Win-in-1 audit re-run** (`tools/e5b_win1_audit.py`, new untracked helper;
3000 legal OCB positions with an immediate uncapturable queen promotion,
1500 White-to-promote + 1500 Black-to-promote, python-chess verified;
pre-fix binary preserved at `/tmp/e5b_prefix_moruesec`):

| metric | main-ref | pre-fix E5-b | post-fix E5-b |
|---|---|---|---|
| old-gate conditions hold (scale would fire) | — | 3000/3000 | 0/3000 fire |
| flattened (\|raw\|>100 → \|eval\|<100) | 0/3000 | **2016/3000** | **0/3000** |
| changed vs raw | 0/3000 | 2999/3000 | **0/3000** |
| mean \|eval\| (mean \|raw\| = 116) | 116 | **29 (~4× flattening)** | **116** |

raw range [−216, 207] (reviewer: ±[105,196]); main-ref == raw on 3000/3000
(validates the independent reference implementation); mirror symmetry 0
asymmetries on 300 sampled. **The family is no longer flattened.** A
1500-position OCB-family fuzz with 40% imminent pawns (reference vs binary):
266 still scaled (the non-imminent ones), 0 mismatches, 0 asymmetries.
General fuzz re-run post-fix: 3000 positions, 0 problems.

## A2. MAJOR-3 FIX — non-circular win-guard tests

New `test_eval_e5b_win_guard_midrange`: five genuine wins with raw **inside**
(100, 300] (the imminent-promotion family: 153, 153, 150, −153, −150) assert
`eval == raw` (unscaled) **and** `|eval| > 100`, plus an explicit assertion
that each FEN's raw sits in (100, 300] (guarding the test against future
FEN drift), plus a discriminating control: a midrange *drawish* OCB position
(raw 125) must still scale to 31 — the guard excludes wins, not the whole
midrange. Pre-fix these evaluate to 26–49 and the test fails (mutation check
in A1); post-fix it passes. The original `test_eval_e5b_win_guard` (>300cp
pins) is kept — it guards the pre-registered letter — but is no longer the
only win-guard coverage.

## A3. MAJOR-2 — MERGE REQUIREMENT for the main agent (read before merging)

The reviewer proved with a live 3-way merge build (`/tmp` copy) that **the
scale must wrap the FINAL total**:

```
raw = material + PST + bishop pair + passers (e5a) + mop-up (e5c)
eval = raw * drawish_scale(...) / 128        ← scale LAST, on the total
```

If e5c's `+ endgame_king_bonus(board)` is textually appended *after* the
scale (the natural merge, since e5c's diff appends at the end of
`evaluate()`), mop-up is added after zeroing and **silently defeats the
term**: KNNvK evaluates **28** instead of 0, KBvK 28, wb_draw 24 (reviewer's
measured bad-order build). **Post-merge acceptance check: KNNvK
(`7k/8/8/8/8/8/8/KNN5 w - - 0 1`) must evaluate to exactly 0.**

Also required at merge (reviewer-confirmed by reading all three diffs):
1. **Dedup `chebyshev`**: e5a (eval.rs:305) and e5b (eval.rs, this diff)
   define identical `fn chebyshev(a: i32, b: i32) -> i32` — compile error
   unless one is kept. e5c adds Manhattan variants; consolidate.
2. **e5a's `KING_TAPER_CAP`→`PHASE_TAPER_CAP` rename + `tapered_value()`
   refactor** vs this diff's main.rs comments referencing `KING_TAPER_CAP`.
3. **Three-way textual conflicts** on the same lines of
   `test_eval_piece_values`, `test_eval_promotion`, `test_eval_bishop_pair`
   (e5a changed the P rows / before-promotion pins; e5c changed the N/B/R/Q
   rows / after-promotion pins; this diff changed the N/B rows + c8=N +
   lone-bishop FEN).
4. **Recompute ALL eval pins post-merge** (reviewer-measured shifts on their
   build): wb_win 439→**1367** (e5a passer +102 + unstoppable +800 + e5c
   mop-up +26), KBBvK 680→**708**, KRvK 500→**525**, this diff's
   defender-pawn pins 220→**202** / 235→**217** / −220→**−202** / 205→**187**
   (e5a passer bonus on the added black a7 pawn), KRK-oracle-adjacent pins
   shift likewise. This diff's new tests pin KRvK=500 and KBBvK=680 in
   `test_eval_e5b_rook_vs_minor` / `test_eval_e5b_win_guard` — they will
   fail post-merge until recomputed. The imminent-promotion pins (153/150/
   −153/−150/31/−32) shift by e5a's passer bonus on the imminent pawn
   (e5a's unstoppable +800 does NOT fire in OCB — the defender has a bishop —
   but the rank bonus does).
5. Re-run the mirror/turn fuzz on the merged binary (reviewer §5.6).

## A4. NIT-1 remediation (helper script wrote outside the worktree)

`tools/e5b_oracles.py` previously imported `search_eval.py` from the main
worktree, which created `/Users/thibaut/ws/morue/tools/__pycache__/` (bytecode
cache). **Removed** (main worktree `tools/` restored to `match.py` +
`search_eval.py` only, verified) and the script is now **self-contained**
(inline UCI driver, no cross-worktree import); all helper runs now use
`PYTHONDONTWRITEBYTECODE=1`. Apologies — rule violation, fixed.

## A5. Re-validation on the post-fix binary (all re-run)

- `cargo test --release`: **148 + 4 pass** (was 146 + 4; +2 new tests),
  6 ignored slow perft as usual; **clippy `--release --all-targets` clean
  (0 warnings)**.
- Bench d6 vs main-ref: **byte-identical** on all 7 positions (scores,
  nodes, bestmoves).
- Oracle/search table (`tools/e5b_oracles.py`): unchanged from §3 — KRK
  mate3 e2f3 and stalemate cp0 e6f7 preserved; 3 flagged cells, all on
  drawish signatures (intended); every clear-win/control cell delta 0.
- Self-play vs greedy: **8W 0D 0L** (all checkmates, seed 42, 100ms).
- Static spot-check vs pre-fix binary and main-ref: counterexample
  38→**153** (= main-ref 153), e7-pawn 37→**150** (= main-ref), e6-pawn
  31→31 (still scales; main-ref raw 125), ocb_fire 20→20 (unchanged).

## A6. Residual notes for the pookie screen (reviewer §5)

- The **6th-rank-passer family still scales by design** (boundary pinned:
  e6 still scales, e7 does not) — a passed pawn one step from the 7th rank
  that is genuinely unstoppable remains scaled. The reviewer's alternative
  fix ("exclude any passed pawn within 2 squares of promotion") was not
  adopted because the requested boundary pin requires 6th-rank pawns to
  keep scaling; **the screen should audit this family** (review §5.2)
  alongside the now-fixed 7th/2nd-rank family.
- MINOR-1 (KBvK/KNvK zeroing is search-invisible, metric-only) stands:
  the screen should decompose the equal-bucket delta by signature.
- MINOR-3 (RvM halves genuine KRvMinor wins, raw ≤ ~259 < 300) stands as
  pre-registered gene behavior; gene 64 is the screen's call (levers: 32,
  or 128 = off).
- The pre-registered MAE target remains **PENDING pookie**; nothing local
  substitutes for it. Local verdict unchanged: **KEEP candidate**, now with
  the MAJOR-1 hole closed, non-circular win-guard coverage, and the merge
  requirements in A3 documented for the main agent.
