# E5-a REVIEW — Passed pawns (tapered + king interaction + unstoppable)

- Reviewer: adversarial independent reviewer (local only; no ssh/pookie; read-only on source; no commit/push)
- Worktree: `/Users/thibaut/ws/morue-e5a`, branch `e5-a`, base `3c102ad`, diff uncommitted (`src/eval.rs` +183/−17, `src/main.rs` +250/−18)
- Pre-registration challenged against: `BASELINE_E5.md` §E5-a (read read-only from `/Users/thibaut/ws/morue/BASELINE_E5.md`; the file is not present inside this worktree — same situation E5-b's log notes)
- Method: full diff read; every pinned value re-derived by hand from the tables; 60+ adversarial FENs run through `--eval` on both the E5-a binary and the reference `/Users/thibaut/ws/morue-main-ref/moruesec` and diffed against independent hand computation; mirror/turn/halfmove/ep sweeps scripted independently (own Python mirror, not the test's `mirror_fen`); `cargo test --release` (144+4 pass), `cargo clippy --release --all-targets` (clean); depth-6 bench both binaries; UCI oracles re-driven; self-play re-run; sibling diffs E5-b/E5-c read for composition.

## VERDICT: SAFE TO SCREEN

Confidence: **high** on eval correctness and guard compliance (every probe matched hand computation exactly, including all race-math boundaries); **the pre-registered MAE target itself remains unverified** — it is only measurable on pookie, and the +800 unstoppable gene is the dominant risk term the screen must quantify (see §6).

No BLOCKERs. No MAJORs in the E5-a diff itself. 4 MINORs, 5 NITs, all listed below with evidence. The merge-time composition items (§5) are MAJOR for the *merge* (not for this diff standalone) and must be handled when E5-a/b/c are combined.

---

## 1. Findings

### BLOCKERs
None.

### MAJORs (in this diff)
None. (Merge-time MAJORs in §5.)

### MINORs

**M1 — The exact "unstoppable fires" boundary (king_steps = pawn_steps + 2) is never pinned by a test.**
`src/eval.rs:303` (`pawn_steps + 1 < king_steps`). The test suite pins the exact *no-fire* boundary once (a5 passer d_p=3 vs king e8 d_k=4 = d_p+1 → 185, `src/main.rs:1465` ladder) and pins *firing* only at d_k=7 (985, 1090, 844, 1040 — all d_k ≥ d_p+3). I verified empirically that the gate fires at exactly d_k = d_p+2 (a4 vs g8 → +855; a3/a2 vs h8 → +835/+820) and correctly does not fire at d_k = d_p+1 (a4 vs f8 → +55; a3 vs f8/g8 → +35; a2 vs f8/g8 → +20) — the code is right. But a mutation making the gate one stricter (`pawn_steps + 2 < king_steps`) would pass **all** existing tests (every firing pin sits at d_k=7 ≥ d_p+3). Add one pin at the exact fire boundary (e.g. `6k1/8/8/8/P7/8/8/4K3 w` → 955, and the capped-pawn case `7k/8/8/8/8/8/P7/4K3 w` → 925). Low severity because the mutation direction is conservative (fewer +800s).

**M2 — Kingless-FEN passer path is unpinned.**
`src/eval.rs:219-224`: with no enemy king, the rank bonus is applied *unscaled* (no distance scaling) and unstoppable is skipped. The only kingless test FEN (`8/8/8/8/8/8/8/p7 b`, `src/main.rs` detection-edges test) has an *inert* pawn (rel rank 6), so it never exercises "valid passer + no king". Invalid input, so low impact, but the documented behavior ("Kingless FENs: no distance scaling, no unstoppable bonus", E5-LOG §1) deserves one pin, e.g. `8/8/8/P7/8/8/8/8 w - - 0 1` → 180 (100+5+80 unscaled, no +800).

**M3 — E5-LOG §8 cross-read table is stale.**
The log states "e5b … does not touch main.rs" (written 21:35). As of review time e5b **has** modified `src/main.rs` (+246/−12, log written 21:40) and e5c also edits main.rs. The log itself says "re-check before merge" — good faith — but the conflict-surface table understates the main.rs three-way conflict (see §5).

**M4 — Comment arithmetic slip in the 645 pin (value itself correct).**
`src/main.rs` `test_eval_passed_pawn_rank_and_taper` comment says "Q d1 (900-10)" and "q d8 (900-10)". `QUEEN_TABLE[59]` is **−5**, not −10 (white Q d1 reads index 3^56 = 59; black q d8 reads 59 directly). The error cancels (symmetric queens), so the pinned total 645 is correct — I re-derived 645 independently and reproduced it from the binary. Fix the comment so a future one-sided edit doesn't inherit a wrong per-piece value.

### NITs

**N1 — Mirror asymmetry on invalid multi-king FENs.** `board.king_square` (`src/board/mod.rs:214`) returns the first king in scan order; on a FEN with two kings of one color (e.g. `4k3/8/8/8/P7/8/8/4K2k w`), the mirror image picks a *different* king and the passer term breaks exact negation (measured: −19045 vs +19845; the reference negates only because it has no king-dependent term). Unreachable in legal play (exactly one king per side); from_fen does not reject it. No action needed for legal positions.

**N2 — Promotion-square distance metric has a blockade blind spot.** Scaling by Chebyshev distance to the *promotion square* (`src/eval.rs:221-223`) gives full bonus when the defending king blockades in front of the pawn but far from the promo square (e.g. white a2 passer, black king a4: d_k=4 → 100% of the rel-0 bonus). The research file (§1.16) specifies promo-square distance for the *race math* (which the implementation matches exactly); for the *scaling ladder* either metric is defensible, and in-front blockaders are usually near the promo square anyway. Impact ≤ ~20cp on the affected (low-rank) passers. Documented as "no stop-square-control gene (not pre-registered)" — consistent with pre-registration.

**N3 — `king_square` re-scans the board once per passed pawn** (`src/eval.rs:219` inside `passed_pawn_bonus`, called per pawn from the loop at `src/eval.rs:40`). Lazy per-passer as the log claims, but with several passers it is several 64-square scans per eval. Perf only; nps differences on bench are within run-to-run noise (flagged, not trusted).

**N4 — from_fen validation asymmetry (pre-existing, out of diff scope).** A white pawn on rank 8 is accepted (`P7/8/...` → 20100) while a white pawn on rank 1 is rejected (ERROR), though a black pawn on rank 1 is accepted and correctly inert (−100). Board code untouched by this diff; noted only because the log's "inert first-rank pawn" test covers the black case only.

**N5 — Movetime self-play is not deterministic.** My re-run (seed 42, movetime 100) reproduced 8W 0D 0L all checkmates, but ply counts differed from the log's range (21–50 vs "21–62") — expected for time-based search. Outcome claim reproduced; exact ply counts are not a stable pin.

---

## 2. Dimension (a) — eval correctness

**Passed-pawn detection (`is_passed_pawn`, `src/eval.rs:237-256`).** Verified by hand + empirically:
- Rank direction both colors: rel = rank−1 (White) / 6−rank (Black); home rank → 0, one step from promotion → 5; rank-1/rank-8 pawns (invalid FENs) inert via the `!(0..6).contains(&rel)` guard *before* any scan — no panic, no out-of-range table index. Empirical: white pawn a8 → delta 0; black pawn a1 → delta 0.
- Adjacent-file logic: scan starts at square+forward (same rank never blocks — correct for the ep side-by-side case, verified 844); enemy pawn ahead on same/adjacent file blocks (a5 vs b6 → delta 0, mutual block with b6 also unpassed); enemy pawn *behind* on adjacent file does not (a5 vs b4 → a5 passed, +80; and b4 itself passed vs white king, −60 → net +20, matching hand computation exactly).
- Wraparound: the `file + df ∈ 0..8` check is correct because `target` always shares the pawn's file (only ±8 steps). Empirical traps both directions: white a4 vs black h6 ahead → a4 still passed (+55 gross); white h4 vs black a2 → h4 passed; black a5 vs white h1/h2 → a5 passed. No wraparound bug.
- Doubled twins: own pawn ahead on same file (df==0) excludes; front twin scores, back twin doesn't. Empirical: a2+a3 → +35 (front only); a2+a3+a4 tripled → +55 (front only); a4+a5 (non-adjacent doubled) → +80 (front only). The back twin can never wrongly count, and the front twin never wrongly fails. (Design note, not a bug: the classic CPW definition ignores own pawns; this variant deliberately excludes the back twin per the E4 survey pitfall — documented, pinned, conservative.)
- Connected passers both score (a5+b5 → +140 gross = 80 + 60 after king-distance scaling) ✓.

**Mirror symmetry.** Exact by construction (bonus computed from passer's perspective, negated for Black; phase, Chebyshev distances, and material gates are all mirror-invariant) and verified empirically with an **independent** Python mirror (vertical flip + color swap + turn/castling/ep mirror): 38/39 pairs negate exactly on the E5-a binary, including unstoppable, doubled, blocked, ep, castling-rights, and tapered-phase FENs. The single failure is the invalid two-black-kings FEN (N1). Turn independence: verify empirically — 10+ FENs (incl. unstoppable 985, doubled 245, connected 350, ep 844) score identically with `w` and `b` to move; `evaluate()` never reads `board.turn`, and the race math uses the conservative defender-moves-first reading, so this holds by construction too. Halfmove clock (0 vs 99) and ep field (d6 vs −) do not affect the eval ✓.

**Hand-verification of pinned values.** I re-derived every new and updated pin from the tables (material + PST + taper + distance scaling + unstoppable) before running the binary; all match, including: 185, 676 ((40·500+80·1900)/2400 = 71 truncating), 645, the full king-distance ladder (105/125/145/125/185/985), −113 (gate closed by defender knight, phase 320 taper 74, king taper (20·320)/2400 = 2), 245/140/125 (doubled), 350 (connected), 150 (adjacent ahead/behind), −319 (enemy rook blockade: rank bonus kept, unstoppable forbidden), 469 (own knight blockade), −100 (inert), 1090, 844, 1040, and the black-perspective pins −125/−985/−245. All 7 updated pre-existing asserts across the 4 touched test functions (piece_values 95→121, 105→125; capture 125→145; promotion 150→1090, −150→−1090; en_passant 5→844, 130→1040) are hand-justified in the test comments and every justification checks out arithmetically (one comment slip, M4). No silent pin changes: every changed value carries a hand computation, and unchanged pins (startpos 0, 1.e4 40, Ruy Lopez 15, king-taper pins, castling pins) were re-verified against the reference binary.

**Edge cases.** Bare kings → 0 ✓; kingless → no panic, documented behavior (M2); promotion-edge (pawn on 7th) → 1090 with +800 correctly gated; invalid rank-1/8 pawns inert ✓; halfmove extremes ignored ✓; ep square ignored ✓.

## 3. Dimension (b) — guard compliance (pre-registered guards challenged)

- **Mirror symmetry exact** — hold (§2).
- **Pinned-FEN tests** — present and correct (§2), with the two coverage gaps M1/M2.
- **No wild swings >100cp on bench** — hold: max |delta| vs reference at depth 6 is **+22cp** (pawn_endgame 95→117); all other bench positions delta 0; zero bestmove flips (reproduced).
- **Win-flip protection for scales / material gate for mop-up / equal-bucket non-firing** — these are E5-b/E5-c guards; E5-a adds no scale and no material gate, so there is nothing of that kind to violate *in this diff*. The analogous risk in E5-a is the **+800 unstoppable misfiring** (one misfire dominates the eval). I attacked it directly:
  - *Race math exactness*: the gate `min(5, chebyshev(pawn,promo)) + 1 < chebyshev(king,promo)` is the research file's own formula (`min(5, dist(pawn,promo)) < dist(king,promo) − kingToMove`, §1.2 pitfalls) with kingToMove=1 (defender-moves-first, turn-independent). I verified the threshold is **exactly** right at every boundary by hand-playing the races: at d_k = d_p+1 the defender king catches the pawn *or the freshly promoted queen* (e.g. a4 vs f8: Kb7 controls a8, Kxa8 after promotion; a2 vs f8/g8 with the double-push cap: king arrives in time) — gate correctly closed; at d_k = d_p+2 the king arrives one tempo too late and cannot capture the promoted piece (distance ≥ 2) — gate correctly open. The `min(5)` double-push cap is exact: a home-rank pawn has never moved (pawns only move forward), and the clear-path check guarantees the double push is legal.
  - *Gate counterexamples tried*: defender king behind the passer (a5 vs k a1 → +880 fires — correct, a king behind can never catch); king blockading on the path (a5 vs k a7 → path check closes gate, rank bonus scaled to 25%); king on promo square (→ 0% scale, gate closed); defender with only pawns (gate correctly stays open — defender pawns adjacent-ahead would have made the pawn non-passed in the first place, pawns behind move away and can never capture the passer; verified a5 vs b4 and a5 vs h2 cases); defender with one minor (gate closed, −113 pin); own piece blockading (gate closed, 469 pin); enemy rook blockading (gate closed, −319 pin); mutual racing passers both earning +800 (h7 vs a7 → net +885; a4 vs h2 → net −850 — both bonuses fire symmetrically, direction correct, tempo not priced — see §6 screen item).
  - *Stalemate-after-promotion trap* (promotion stalemates the defender → +800 misprices a draw): considered and largely discounted — boxing in a defender king requires it near the promotion corner, which means d_k ≤ 2, which closes the gate (needs d_k ≥ d_p+2 ≥ 3). Residual risk small; still worth a screen look (§6).
- **Turn independence** (pinned property) — hold (§2).

## 4. Dimension (c) — test quality

- **Would tests catch a sign error?** Yes — strongly. The 16-FEN dedicated mirror test + 3 FENs in the shared array + explicit black-perspective pins (−125/−985/−245) fail immediately if the Black negation is dropped or doubled; my independent mirror sweep confirms the property holds on the binary, not just in the test's own `mirror_fen`.
- **Would tests catch a gate failure?** Mostly. Defender-material gate (pinned −113), path-blockade gates (pinned −319/469), no-fire race boundary (pinned 185), king-on-promo-square (pinned 105). Gap: the exact *fire* boundary (M1) and the kingless-passer path (M2).
- **Updated pre-existing pins hand-justified or silently changed?** Hand-justified — all 7 changed asserts carry correct hand computations in comments (one comment slip, M4) and I re-derived each independently. No silent changes detected; unchanged pins re-verified against the reference binary (300 random no-pawn positions byte-identical, §5 taper check).
- Test count claim 144+4 (baseline 139+4, +5 new tests) reproduced exactly; clippy clean reproduced.

## 5. Dimension (d) — composition risk (E5-b / E5-c diffs read)

**Semantic composition: sane, with guarded interactions.** Terms add (E5-a passer bonus in-loop; E5-c `endgame_king_bonus` appended to the total); scales multiply (E5-b `raw * drawish_scale / 128` applied to the whole total). I checked every cross-interaction:
- **E5-b wrong-bishop scale (=0) × E5-a +800**: cannot co-fire. The signature requires the lone king within Chebyshev ≤ 1 of the promotion square ⇒ king_steps ≤ 1 < pawn_steps+2 always ⇒ E5-a's unstoppable gate is mathematically closed in every wrong-bishop position. The rank bonus (≤ ~20cp there) gets flattened along with everything else — chess-correct (those positions are theoretical draws).
- **E5-b lone-minor / rook-vs-minor scales**: signatures require zero pawns on the relevant side(s) ⇒ E5-a's term cannot fire. No interaction.
- **E5-b OCB scale × E5-a**: OCB is gated on `|raw| ≤ 300`; E5-a bonuses only *raise* |raw| ⇒ the gate closes more often post-merge (safe direction — less scaling, never more). Residual: E5-b's win-guard ("never flips a >300cp position below 100cp") was calibrated on pre-E5-a raw scores; post-merge raw includes passer bonuses and mop-up, so the guard must be **re-verified on the combined eval** (screen item).
- **E5-c mop-up gate × E5-a**: the gate reads `material_balance` (material only, kings excluded) — E5-a's bonuses do not affect it, so mop-up still never fires in materially-equal positions even when E5-a adds +800 (e.g. unstoppable KPK: balance +100 < 300 ⇒ mop-up silent; no double-counting of the win). Additive co-firing when material lead ≥ 300 and passers exist is sane (mop-up ≤ ~49cp).
- **E5-c tropism** approximates pawn classes by advancement because "morue has no passed-pawn classification (that is E5-a territory)" — post-merge, E5-c could use `is_passed_pawn` for the tropism classes. Refinement opportunity, not a conflict.

**Merge-time MAJORs (mechanical, must be handled when combining):**
1. **Duplicate `fn chebyshev`**: E5-a (`src/eval.rs:305`) and E5-b both define a free `chebyshev(a: i32, b: i32) -> i32` in eval.rs. I compared them line by line — semantically identical (max of abs file/rank differences). Applying both diffs blindly = compile error; resolve by keeping one shared copy.
2. **Three-way `evaluate()` conflict**: E5-a adds the `Kind::Pawn` branch inside the piece loop (`src/eval.rs:40`); E5-b replaces the bishop counters with `SideCensus` and wraps the return in the scale; E5-c appends `+ endgame_king_bonus(board)`. Merge must keep all three, with the **scale applied last to the sum of all additive terms** — if E5-c's bonus (or E5-a's) ends up added *after* scaling, it escapes the drawish scales (semantic change).
3. **Pin recomputation post-merge (concrete list, verified by hand):**
   - E5-a pins with |material balance| ≥ 300 gain E5-c's mop-up term and **change**: 676 (balance +600), 645 (+600), −319 (−400), 469 (+420). Pins with |balance| < 300 are unchanged (185, 985, 105, 125, 145, 245, 350, 150, 1090, 844, 1040, −113 at −220, etc.).
   - **Direct pin conflict on identical FENs**: E5-c kept `4k3/8/8/8/8/1P6/8/4K3` at **95** and `4k3/8/8/8/8/8/P7/4K3` at **105** ("gate closed" — correct for E5-c standalone), while E5-a updated the same two FENs to **121/125**. Post-merge correct values are 121/125 (E5-c's gate doesn't fire there; E5-a's term does — both verified empirically). E5-c's pins must be updated at merge.
   - E5-b's pins on FENs containing passers change post-merge (E5-a's bonus enters `raw` pre-scale; e.g. its `4k3/p7/3b4/8/8/3B4/PPP5/4K3` OCB FEN has a passed c2 pawn worth +10 pre-scale). E5-b's OCB raw-gate behavior on passer positions also shifts.
   - The shared `test_eval_mirror_symmetry` FEN array: all three experiments add FENs (E5-a added 3) → textual conflict (E5-a's log correctly predicts this, citing E2); post-merge every array FEN must negate exactly under the *combined* eval — re-run required.
4. **Taper rename**: `KING_TAPER_CAP` → `PHASE_TAPER_CAP` + `tapered_value()` refactor — **zero** touches in E5-b/E5-c (grepped) ⇒ no conflict. Verified inert: the refactor is arithmetic-identical (same truncation-toward-zero division, same cap 2400), 300 random no-pawn positions score byte-identical to the reference binary, and all pre-existing king-taper pins pass unchanged.
5. E5-a log §8's conflict table is stale re: e5b main.rs (M3).

## 6. Dimension (e) — honesty / reproduction

Every local number in E5-LOG.md that I re-measured **reproduces exactly**:

| claim | result |
|---|---|
| 144+4 tests pass, clippy clean | reproduced (144+4, 0 warnings) |
| bench d6: pawn_endgame 95→117 (+22), all else delta 0, zero bestmove flips, krk nodes 15438 identical | reproduced exactly (both binaries re-run) |
| static probes 185/145/105/985/−113/1090/245 | reproduced exactly via `--eval` |
| oracles byte-identical (stalemate cp0 e6f7 16/38/974 nodes; KRK cp516/cp518 b8b7, mate3 e2f3 15438) | reproduced exactly via fresh UCI driver |
| self-play 8/8 vs greedy | reproduced (8W 0D 0L, all checkmates; ply counts vary — movetime search is not deterministic, N5) |
| gene A tables left in diff | verified (`PASSED_PAWN_MG/EG` match the log's gene A row) |

No cherry-picking detected. The log is explicit and repeated that the pre-registered MAE target is **pending the pookie screen** and that no local result substitutes for it — accurate. The log also honestly flags the +800 as "the first gene to suspect" and names gene C as fallback. The bench suite's weak coverage of passers (one position) is disclosed by the implementer, not hidden.

**What the pookie MAE screen must check** (pre-registered targets + this diff's specific risks):
1. Pre-registered: endgame-bucket (<10 pieces) static MAE −3% or more; full dev MAE within +0.5%; equal bucket (|label|<100) regression ≤ +2%; search MAE@200ms within the A4 band; @200ms gate no significant regression.
2. **KPK / pawn-endgame sub-bucket breakdown**: the +800 unstoppable dominates these statics (a won KPK scores ~+1090). Check the gate's precision against labels — specifically positions where the defender has only pawns (gate open; defender counter-play/races not priced) and **mutual racing passers where both sides earn +800** (tempo unpriced; net can misprice close races).
3. **Equal bucket**: passer bonuses fire in materially equal positions by design; the king-distance ladder dampens but does not eliminate them — verify the ≤ +2% band holds.
4. **Blockaded passers** (enemy/own piece on the stop square) still earn the rank bonus (documented simplification, no stop-square gene) — quantify its MAE impact in the endgame bucket; if the target misses, this and the +800 are the two first suspects (implementer's own ranking: +800 first).
5. **If screened together with E5-b/E5-c post-merge**: re-verify E5-b's win-flip guard on the combined eval (raw now includes passer bonuses and mop-up), the recomputed pins listed in §5, and one full mirror-symmetry run over the merged shared FEN array.

---

## Summary

The E5-a implementation is **correct on every probe I could construct** — detection logic (both colors, adjacent files, wraparound traps, doubled twins), the tapered tables, the king-distance ladder, and above all the unstoppable +800 gate, whose race math I verified to be *exactly* right at every boundary (fires at d_k = d_p+2, correctly closed at d_k = d_p+1 where the defender catches the pawn or the promoted queen; double-push cap exact). Mirror symmetry and turn independence hold exactly and were verified with independent tooling. All pinned values — new and updated — are hand-justified and reproduce. The implementer's local numbers are honest and reproducible; the MAE target is correctly deferred to pookie. Recommend **SAFE TO SCREEN**, with M1/M2 test pins added if a re-spin is cheap, and the §5 merge checklist mandatory before any combined E5-a+b+c merge. The screen's attention should focus on the +800 gene's precision in the KPK/pawn-endgame sub-bucket and on mutual passer races.
