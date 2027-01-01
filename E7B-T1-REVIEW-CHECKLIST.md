# E7b-T1 independent-review checklist — blocked/blockaded passed-pawn penalty (−20)

STATUS: **UNVERIFIED — pending CPU token.** Implementer-measured numbers below
are NOT a KEEP claim. Per the master's instruction, KEEP is claimed only after
an independent reviewer reproduces the targets on this exact branch.
Do not push as verified; do not merge.

## 1. Scope of this branch

- Base: `origin/main` @ `4546630` (clean).
- Contains ONLY experiment E7b-T1: a flat −20 cp penalty per blockaded
  passed pawn (`blocked_passer_penalty` + allocation-free
  `square_attacked_by` in `src/eval.rs`, tests in `src/main.rs`).
- Diff stat vs origin/main: **2 files, +247/−2** (`src/eval.rs` +166/−2,
  `src/main.rs` +83).
- Explicitly EXCLUDED: E7b-T2 (pawn-ending scale-UP, reverted negative
  result) and E7b-T3 (material-magnitude scaling, WIP paused). Verified:
  the applied patch contains zero `PAWN_ENDING_SCALE` / `MATERIAL_SCALE` /
  `pawn_count` code.
- Zero new dependencies; eval remains allocation-free (the board's
  `attackers_to` allocates a `Vec`, which is why a local boolean predicate
  exists); turn-independent White-perspective contract preserved.

## 2. Term definition (as implemented)

A pawn is a **passer** iff no enemy pawn stands on its own or adjacent
files on any rank ahead, AND no own pawn stands ahead on the same file
(back-twin exclusion — at most one passer per file per side).
A passer is **blockaded** iff its stop square (directly ahead) is
occupied by ANY piece (own or enemy) OR attacked by an enemy piece
(pseudo-legal attack, pins ignored — see audit §4).
Penalty: −20 cp per blockaded passer, both phases, White−/Black+.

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

## 4. Semantic audit — `square_attacked_by` vs board attack semantics

Compared line-by-line against `Board::attackers_to` +
`first_piece_on_ray` (src/board/mod.rs) on the clean base:

| Aspect | Board `attackers_to` | New `square_attacked_by` | Verdict |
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

## 5. Correctness concerns (for the reviewer to weigh)

1. **Unstoppable / promotion-square edge (main concern).** A passer on
   its 7th rank whose promotion square is EMPTY but enemy-attacked
   (e.g. white pawn e7, black rook a8 controlling e8) is penalized −20
   even though it promotes next move. Scout2 idea #3's "unstoppable must
   take precedence" guard was written for the E5-a +800-bonus context;
   morue has NO passer bonus, so there is no bonus to protect — the open
   question is whether −20 on an about-to-promote passer is eval-wrong.
   Empirically the term net-helps (implementer screen, §6), but this
   edge is real. If the reviewer objects, the pre-declared retry gene
   (b) occupied-only blockade drops the control check and never
   penalizes empty-but-attacked promotion squares.
   - Enemy piece ON the promotion square → genuinely blockaded (pawn
     cannot advance straight) ✓ correct.
   - Enemy king on/adjacent to the stop square → classic king blockade ✓
     correct (the main endgame case this term targets).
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

## 6. Implementer-measured results (e7b worktree, gene −20) — PENDING independent reproduction

Full dev static screen (`tools/static_mae.py`, /tmp/sample_dev.tsv):
full **137.7 (−0.65%)**, equal −1.40%, endgame −1.26%, target
blocked_passer sub-bucket **157.22 → 154.41 (−1.79%)**, rho 0.298
(−0.002, within −0.005 guard), sign 0.759 (−0.001, within −0.003
guard). Retry gene −10 also positive but weaker. 141+4 tests passed,
clippy clean, bench |Δ|≤20 cp, oracles byte-identical, self-play 8/8
vs greedy. fastgate A/B: not yet run on this clean branch.

**These numbers are implementer-measured on the e7b working tree, not
on this clean branch, and are NOT a KEEP claim.**

## 7. Reviewer reproduction steps (once CPU token granted)

- [ ] `cargo test` on this branch — all tests pass, incl. the 6 T1 pins
      (−395 occupied / −195 controlled / +125 free passer / +605 own
      piece on stop / +180 back-twin / +395 black mirror), the
      turn-independence loop, the +520→+500 win-flip pin, and the
      mirror-symmetry test.
- [ ] `cargo clippy` clean; confirm zero new deps and zero allocation in
      the eval path (`square_attacked_by` returns bool).
- [ ] Re-audit §4 table against src/board/mod.rs independently.
- [ ] Weigh concern §5.1 (unstoppable/promo-square edge); if objecting,
      run pre-declared retry gene (b) occupied-only.
- [ ] Build release binary; run full dev static screen:
      `python3 tools/static_mae.py --engine <bin> --tsv /tmp/sample_dev.tsv --jobs 2`
      (jobs≤2 per master throttle) and compare against §3 targets and
      canonical baseline.
- [ ] Run blocked_passer sub-bucket screen (/tmp/e7b_buckets.py
      `score <bin>` mode) — target 157.22 → ≤156.4 (−>0.5%).
- [ ] fastgate d6 A/B vs /Users/thibaut/ws/morue-main-ref/moruesec.
- [ ] Only then: state KEEP/REVERT with reproduced numbers.

## 8. Verdict

**UNDECIDED — KEEP not claimed.** Branch prepared for independent
review; all implementer numbers pending reproduction under CPU token.
