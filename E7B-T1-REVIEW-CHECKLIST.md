# E7b-T1 independent-review checklist — blocked/blockaded passed-pawn penalty (−20)

STATUS: **UNVERIFIED — pending CPU token.** Implementer-measured numbers below
are NOT a KEEP claim. Per the master's instruction, KEEP is claimed only after
an independent reviewer reproduces the targets on the exact branch.
Do not push as verified; do not merge.

Branches:
- `e7b-t1` @ `f5d1ba1` — T1-start (−20, stop square occupied OR
  enemy-controlled). Independently reproduced by review/master:
  full 137.685520, equal 105.827934, endgame 156.421901,
  blocked_passer 157.22 → 154.41 (n=15,343, −1.79%), passer_any
  161.84 → 159.89, pawn_ending 104.24 → 102.46.
- `e7b-t1-occupied` (this worktree) — T1-retry2 "occupied-only", the
  PRE-DECLARED retry (b): drop the enemy-control check. Created from
  `f5d1ba1`; see §9 for its pre-registered targets and results.

## 1. Scope of these branches

- Base: `origin/main` @ `4546630` (clean).
- Contains ONLY experiment E7b-T1: a flat −20 cp penalty per blockaded
  passed pawn (`blocked_passer_penalty` in `src/eval.rs`, tests in
  `src/main.rs`). T1-start additionally had an allocation-free
  `square_attacked_by` predicate; T1-retry2 removes it (no attack
  semantics remain in the eval).
- Gene-a diff stat vs origin/main: 2 files, +247/−2 (`src/eval.rs`
  +166/−2, `src/main.rs` +83). Gene-b diff vs `f5d1ba1`: see §9.
- Explicitly EXCLUDED: E7b-T2 (pawn-ending scale-UP, reverted negative
  result) and E7b-T3 (material-magnitude scaling, WIP paused). Verified:
  the applied patch contains zero `PAWN_ENDING_SCALE` / `MATERIAL_SCALE` /
  `pawn_count` code.
- Zero new dependencies; eval remains allocation-free; turn-independent
  White-perspective contract preserved.

## 2. Term definition

T1-retry2 (this branch, occupied-only): a pawn is a **passer** iff no enemy
pawn stands on its own or adjacent files on any rank ahead, AND no own
pawn stands ahead on the same file (back-twin exclusion — at most one
passer per file per side). A passer is **blockaded** iff its stop square
(directly ahead) is **occupied by ANY piece (own or enemy)**. An empty
stop square is never blockaded. Penalty: −20 cp per blockaded passer,
both phases, White−/Black+.

T1-start (superseded, on `e7b-t1`): blockaded ⇔ stop square occupied OR
attacked by an enemy piece (pseudo-legal). Dropped after review
confirmed the over-penalty in §5.1.

## 3. Pre-registered targets (verbatim from E7b-LOG.md, written BEFORE measurement)

Guard bands: full dev MAE within **+0.5%**; no standard bucket regresses
**>+2%**; Spearman within **−0.005**; sign within **−0.003**.

- **T1 target:** blocked_passer sub-bucket (n=15,343) MAE improves
  **>0.5%** vs baseline 157.22, with full dev MAE within +0.5% and no
  standard bucket >+2%.

Keep rule: KEPT iff (a) all guard bands pass AND (b) at least one
improvement beyond noise: target-bucket MAE −>0.5%, OR full MAE −>0.5%,
OR Spearman +≥0.003, OR sign +≥0.003. Otherwise REVERT (negative result).
Pre-declared retry genes: (a) −10 flat; (b) occupied-only blockade
(drop the enemy-control check).

Canonical baseline (origin/main, full dev sample n=46,553):
full 138.6132 / equal 107.3045 / 100–500 216.3712 / ≥500 515.7581 /
≥20pc 122.0190 / 10–19 140.4 / <10 endgame 158.4295 / rho 0.29954 /
sign 0.75956. blocked_passer sub-bucket baseline: **157.22** (n=15,343).

## 4. Semantic audit — T1-start's `square_attacked_by` vs board attack semantics

(The table below documents T1-start on `e7b-t1`. T1-retry2 deletes
`square_attacked_by` entirely — with no attack check in the eval, no
attack-semantics audit surface remains.)

Compared line-by-line against `Board::attackers_to` +
`first_piece_on_ray` (src/board/mod.rs) on the clean base:

| Aspect | Board `attackers_to` | Gene-a `square_attacked_by` | Verdict |
|---|---|---|---|
| Pins | ignored (pseudo-legal) | ignored (pseudo-legal) | ✓ consistent — FIDE 3.3: a pinned piece still attacks; standard eval convention |
| Pawn attacks | `pawn_rank = rank − forward_offset/8` (White: rank−1, Black: rank+1), files ±1 bounded | identical logic, explicit per color | ✓ equivalent |
| Knight attacks | 8 (df,dr) offsets, bounded | same 8 offsets, bounded | ✓ identical |
| King attacks | 8 neighbors | 8 neighbors | ✓ identical |
| Slider rays | step offsets ±8/±1 (rook/queen), ±9/±7 (bishop/queen) via `first_piece_on_ray` with file-wrap break; first piece met decides | (df,dr) coordinate rays, `(0..8)` bounds (wrap impossible by construction); first piece met decides; rook/queen orthogonal, bishop/queen diagonal | ✓ equivalent outcomes |
| En passant | not included | not included | ✓ consistent (ep is a move, not a static attack; irrelevant for stop-square control) |
| Own pieces | never counted as attackers (color filter) | never counted as attackers; own occupancy handled by separate `occupied` flag | ✓ consistent |
| Allocation | allocates `Vec` (forbidden in eval) | bool predicate, stack-only closure | ✓ allocation-free |
| Mirror symmetry | — | under color-mirror (s→s^56, colors swap) pawn look-behind direction flips consistently; knight/king/slider offsets symmetric | ✓ verified end-to-end by mirror + turn-independence tests |

## 5. Correctness concerns

1. **Unstoppable / promotion-square edge — RESOLVED under T1-retry2 by
   construction.** T1-start penalized a passer on its 7th rank whose
   promotion square was EMPTY but enemy-attacked (e.g. white pawn e7,
   black rook a8 controlling e8) −20 even when the square was
   own-defended (white king d7) — a protected e8=Q+ (reviewer-confirmed
   over-penalty). T1-retry2 never penalizes an empty stop square, so the
   edge cannot occur; pinned by the own-defended probe
   (`r7/3KP3/8/8/8/8/3k4/8 w` → −350 = pre-term ref; T1-start scored
   −370). Enemy piece ON the promotion square remains genuinely
   blockaded (pawn cannot advance straight) ✓; enemy king on the stop
   square remains the classic king blockade ✓.
2. **Win-flip bound.** At most one passer per file per side (back-twin
   exclusion) → ≤8 passers/side → max |penalty| = 160 cp/side. Pinned
   win-flip test: a +520 cp clear win with a blockaded passer evaluates
   +500 — cannot flip a ≥300 cp decisive position. Net two-sided swing
   bounded by 320 cp only in the impossible 8-vs-8 extreme.
3. **Illegal-FEN safety.** Promotion-rank pawns are skipped
   (`stop_rank` bounds check) — no panic on illegal FENs.
4. **Double-counting with PAWN_TABLE.** A blockaded passer on the 7th
   still keeps its +50 rank PST; the −20 partially offsets it. This is
   intended (blockade restrains but does not erase the advanced pawn)
   and is covered by the screen measurement, not by a separate guard.

## 6. Gene-a implementer-measured results (e7b worktree) — record only

Full dev static screen (`tools/static_mae.py`, /tmp/sample_dev.tsv):
full **137.7 (−0.65%)**, equal −1.40%, endgame −1.26%, target
blocked_passer sub-bucket **157.22 → 154.41 (−1.79%)**, rho 0.298
(−0.002, within −0.005 guard), sign 0.759 (−0.001, within −0.003
guard). T1-retry1 (−10) also positive but weaker. 141+4 tests passed,
clippy clean, bench |Δ|≤20 cp, oracles byte-identical, self-play 8/8
vs greedy. Independently reproduced on `f5d1ba1` by review/master
(see header). Gene-a fastgate A/B: not run on the clean branch.

## 7. Reviewer reproduction steps (T1-retry2, once CPU token granted)

- [ ] `cargo test --release -j 1` on `e7b-t1-occupied` — all tests pass,
      incl. the T1 pins (−395 occupied / −175 empty-attacked-not-
      blockaded / −350 own-defended probe / +125 free passer / +605 own
      piece on stop / +180 back-twin / +395 black mirror), the
      turn-independence loop, the +520→+500 win-flip pin, and the
      mirror-symmetry test (probe FEN included).
- [ ] `cargo clippy --release -j 1 -- -D warnings` clean; confirm zero
      new deps and zero allocation in the eval path (T1-retry2 has no
      attack predicate at all).
- [ ] Build release binary; run precise full-dev screen at jobs2
      (`/tmp/e7_precise_j2.py <bin>`) and compare against §3/§9 targets.
- [ ] Run target sub-buckets at jobs2
      (`uv run --with python-chess python3 /tmp/e7b_buckets_j2.py score <bin>`)
      — blocked_passer target ≤ 156.43.
- [ ] Only then: state KEEP/REVERT for T1-retry2 with reproduced numbers.

## 8. Verdict

**UNDECIDED — KEEP not claimed** for either gene. T1-start reproduced by
independent review but carries the §5.1 over-penalty; T1-retry2 removes
the edge by construction and is measured under §9.

## 9. T1-retry2 (occupied-only) retry — pre-registration and results

Pre-registered BEFORE any T1-retry2 measurement (CPU token, sequential,
jobs≤2, no fastgate/matches/bench/push). T1-retry2 = pre-declared T1
retry (b): blockaded ⇔ stop square occupied by any piece.

Targets (same T1 keep rule applied to T1-retry2):
- blocked_passer sub-bucket (n=15,343; classifier = T1-start definition
  occupied ∨ enemy-controlled; baseline 157.22): MAE **≤ 156.43**
  (−>0.5%).
- Guards vs canonical baseline: full ≤ 139.306 (+0.5% band on
  138.6132); no standard bucket >+2%; rho ≥ 0.29454; sign ≥ 0.75656.
- Own-defended probe (`r7/3KP3/8/8/8/8/3k4/8 w`): penalty exactly 0,
  eval = pre-term ref **−350** (T1-start: −370).
- All previous pins retained; occupied-stop pins unchanged
  (−395/+605/+180/+395/+500); the empty-attacked pin becomes −175 (= ref).

Anchors (T1-start, independently reproduced on `f5d1ba1`): full
137.685520, equal 105.827934, endgame 156.421901, blocked_passer
154.41, passer_any 159.89, pawn_ending 102.46.

Pre-registered question: does occupied-only PRESERVE the target gain
(blocked_passer ≤ 156.43) while REMOVING the own-defended edge? T1-retry2
is expected to land between T1-start and baseline on penalized buckets
(fewer positions penalized).

Results (measured under the granted CPU token, sequential, jobs≤2, on
branch `e7b-t1-occupied`; binary probed to confirm T1-retry2):
- `cargo test --release -j 1`: **141+4 passed, 0 failed** (incl. both
  T1 tests; hand-computed pins −175 and own-defended probe −350
  verified first try).
- `cargo clippy --release -j 1 -- -D warnings`: **clean**.
- Binary `--eval` probes: own-defended probe **−350** (= pre-term ref;
  T1-start scored −370), empty-attacked **−175** (T1-start −195),
  occupied **−395**, win-flip **+500** — all match the pins.
- Precise full dev (jobs2, `/tmp/e7_precise_j2.py`):
  `full=138.1257 eq=106.5469 100-500=216.7446 >=500=518.0187
  >=20pc=121.9091 eg=157.3463 rho=0.29913 sign=0.75839`.
  vs canonical baseline: full **−0.35%**, eq −0.71%, 100-500 +0.17%,
  ≥500 +0.44%, ≥20pc −0.09%, eg −0.68%, rho −0.00041, sign −0.00117
  — **ALL GUARDS PASS** (full ≤139.306; no bucket >+2%; rho ≥0.29454;
  sign ≥0.75656).
- Target buckets (jobs2, `/tmp/e7b_buckets_j2.py`):
  **blocked_passer n=15343 MAE=155.74** (baseline 157.22 → **−0.94%**;
  pre-registered bar ≤156.43 **CLEARED**; T1-start 154.41),
  passer_any n=22117 MAE=160.81 (161.84 → −0.64%; T1-start 159.89),
  pawn_ending n=1794 MAE=103.63 (104.24 → −0.59%; T1-start 102.46).
- Verdict vs the pre-registered question: **YES** — occupied-only
  PRESERVES the target gain (blocked_passer −0.94%, beyond the −0.5%
  noise bar) and REMOVES the own-defended edge (probe penalty exactly
  0, eval = ref −350). Keep rule satisfied: all guards pass AND
  target-bucket improvement beyond noise. T1-retry2 retains roughly half
  of T1-start's bucket gain (1.48 of 2.81 cp) in exchange for semantic
  cleanliness: no attack semantics remain in the eval and the diff
  shrinks (square_attacked_by deleted).

## 10. Candidate status (post-rebase, e5b-review conditional-GO)

Naming unified in this revision: T1-start / T1-retry1 / T1-retry2
(definition in `E7b-LOG.md` candidate addendum).

Branch `e7b-t1-occupied` has actual base/merge-base
`17665d23e37aca8b97d7fb41393835ddd6ad5685` (second rebase target; first
was `fdde0c3`; current `origin/main` is `233dff9c12b31237b0028033fb9939671f1f7973`).
The earlier `e50bf80` base wording was incorrect; that full commit is
pinned only as the G1 suite source archive. Code head `86dddd8`
(pre-rebase `fa52243`; src blobs unchanged, diff byte-identical).
Published as a **CANDIDATE — NOT MERGE APPROVED** PR.
Full results, the recovered 10–19pc bucket (139.9362 cp, n=18,595,
−0.31% vs the canonically recovered 140.3715 at matched precision;
see the corrected R2 in `E7b-LOG.md`), all required disclosures, and
the pre-committed G1 fixed-depth gate / G2 fresh-232k bars plus the
R5 evidence-hygiene rerun pre-registration live in `E7b-LOG.md`
(candidate addendum, sections R1–R5/G1/G2). T1-start
(branch `e7b-t1` @ `f5d1ba1`; intermediate commit `07f6229` in this
history) remains **DO-NOT-SCREEN**.
