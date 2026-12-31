# E4-d LOG — countermove heuristic, LMP, futility pruning

Date: 2026-12-31. Worktree: `/Users/thibaut/ws/morue-e4d`, branch `e4-d`
(from `main` @ 3c3eb35). Local only; no commit, no push. Reference
binary: `/Users/thibaut/ws/morue-main-ref/moruesec` (byte-identical
fixed-depth numbers to this worktree's baseline build — verified).

Ideas tried (none overlap siblings: PVS=E4-a, history=E4-b, SEE=E4-c;
main agent already did LMR/aspiration/corrhist):

1. **Countermove heuristic** (ordering) — cycles 1–2 — REVERTED (marginal)
2. **Late move pruning** (move-count pruning) — cycles 3–8, 16 — REJECTED (chaotic)
3. **Futility pruning** (margin-based frontier pruning) — cycles 9–15 — **KEEP (recommended)**

Method: fast loop per cycle = small edit → `cargo build --release`
(~1s) → `tools/search_eval.py bench --depth 6` (7 positions) + oracle
FENs via UCI sleep pattern (`tools/e4d_oracle.sh`, untracked helper:
stalemate `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1`, KRK
`1R6/8/8/8/8/7k/4K3/8 w - - 0 1`) → record nodes+scores vs reference →
next gene. Fixed-depth nodes/scores are deterministic (TT is a
fixed-size Vec indexed by key mask; zobrist uses a fixed seed; re-runs
reproduce exactly — verified). nps/timing is noisy under sibling load:
flagged, never decided on; controlled A/B (reference vs candidate
alternating in one script) used where timing mattered.

Baseline (cycle 0), depth 6, = reference exactly:

| position | nodes | score | bestmove |
|---|---|---|---|
| startpos | 63,444 | cp0 | b1c3 |
| kiwipete | 780,305 | cp70 | e2a6 |
| bookexit1 | 224,920 | cp35 | d4b3 |
| bookexit2 | 209,849 | cp−15 | b1c3 |
| krk | 15,438 (d5) | mate3 | e2f3 |
| pawn_endgame | 2,311 | cp95 | e2e3 |
| tactical | 195,752 | cp5 | b1c3 |
| **TOTAL** | **1,492,019** | | |
| oracle stalemate | 974 | cp0 | e6f7 |
| oracle krk | 15,438 | mate3 | e2f3 |

---

## Gene 1 — Countermove heuristic (cycles 1–2): REVERTED

Implementation: `countermoves[[Option<Move>; 64]; 64]` indexed by the
previous move's `[start][target]`; `move_path: Vec<Option<Move>>`
parallel to `path` (None at root/null moves); store the quiet
beta-cutoff move as the countermove of the move that led to the node;
lookup at node entry, ordered via `move_score` band. Quiescence
untouched. Per-search table (same hygiene as killers).

| cycle | variant | total nodes @d6 | Δ vs base | notes |
|---|---|---|---|---|
| 1 | countermove +400 (below killers 500) | 1,477,103 | −1.0% | startpos +2.4%, bookexit1 −2.7%, bookexit2 −2.4%, tactical −2.8%, krk +1.4%; all scores/bestmoves identical; oracles pass |
| 2 | countermove +600 (above killers) | 1,485,096 | −0.5% | **startpos +27.4%** (demoting killers hurts); bookexit2 −10.3%; scores identical |

Verdict: marginal and mixed; consistent with the E4 research survey
(§9/§15: plain countermove ≈ 0–5 Elo). Reverted; not worth the merge
surface. (A @400 retry as a combo on top of futility was considered and
skipped: mixed sign, extra state.)

## Gene 2 — Late move pruning (cycles 3–8, 16): REJECTED

All variants: skip late quiet non-promotion moves at shallow depth,
never in check, never a move giving check (verified on the child
position via cached enemy-king square — semantics-preserving
optimization, cycle 5 reproduced cycle 3 node counts exactly), sound
TT stores under pruning (cycle 7: `pruned_any` → store Lower only, or
nothing). An inert-LMP build (threshold = usize::MAX) reproduced the
baseline exactly, so the loop restructuring itself was clean.

| cycle | config | total @d6 | Δ | score drift vs base |
|---|---|---|---|---|
| 3 | depth≤2, first 4 moves | 800,679 | −46.3% | startpos cp0→cp45 + bestmove change; **kiwipete cp70→cp−10**; bookexit1 cp35→cp20; bookexit2 cp−15→cp−35. Oracles pass. nps halved (full `is_in_check(&child)` guard per candidate) |
| 4 | depth≤1 only, first 4 | 1,472,346 | −1.3% | drift persists (startpos cp45, tactical cp45+move change); nodes UP on bookexit1 +21%, bookexit2 +8.5%, tactical +24.5% |
| 5 | = cycle 3 + cached king square | = cycle 3 | −46.3% | semantics-preserving opt confirmed (identical nodes); nps still low |
| 6 | depth==2 only, first 4 | 1,414,832 | −5.2% | per-node speed restored (A/B: 672k vs 665k nps; kiwipete 0.90s vs 1.17s abs) BUT bookexit1 **+62.6% nodes**, cp35→cp−25; bookexit2 cp−15→cp−55 |
| 7 | = cycle 6 + sound TT stores | 1,415,215 | −5.1% | ≈ cycle 6: store policy not the drift driver (kept for soundness) |
| 8 | depth==2, first 8 moves | 1,479,626 | −0.8% | bookexit1 fixed (+1.4%) but **tactical +87% nodes** — whack-a-mole |
| 16 | depth==2, first 4 **quiets only** (survey §3 fix) | 1,688,676 | **+13.2% (worse than base)** | bookexit1 +105% nodes/cp35→cp10; tactical +88%/cp5→cp−10; startpos bestmove change |

Mechanism of the chaos: pruning a move that would have caused a beta
cutoff turns the node fail-low, removing the parent's cutoff and
expanding its subtree — net nodes can go UP; count-based thresholds
interact chaotically with this engine's TT/cutoff dynamics. Every one
of 7 variants either drifted scores, exploded nodes on some position,
or both. Consistent with research survey §14 ("LMP × futility: expect
one to subsume the other") — futility (score-based condition) is the
clean mechanism here. **LMP rejected; negative result reported.**

## Gene 3 — Futility pruning (cycles 9–15): KEEP (recommended)

Implementation (final state, `src/search.rs` +61/−2): at nodes with
`depth <= 2`, for quiet non-promotion moves, skip the move when
`stand_pat + FUTILITY_MARGIN * depth <= alpha` (margin 50cp at depth 1,
100cp at depth 2; pawn = 100cp). Guards: never in check (lazy cached),
never captures/promotions, never a move giving check (child-position
test with per-node cached enemy-king square — mate threats survive).
`stand_pat` evaluated lazily once per node. Sound TT stores: when any
move was pruned, store only a Lower bound (if a move raised alpha) or
nothing — an Exact/Upper store would claim a bound the search did not
establish.

Margin sweep at depth 6 (all with the guards above):

| cycle | margin (d1/d2) | total @d6 | Δ vs base | drift |
|---|---|---|---|---|
| 9 | flat 150, depth≤1 only | 1,212,214 | −18.8% | **none** (all 7 scores+bestmoves identical; oracles identical) |
| 10 | 150 / 300 | 1,093,447 | −26.7% | none |
| 11 | 150 / 300 / 450 (depth≤3) | 1,089,285 | −27.0% | none, but only krk improved (9652→8362); extra eval cost not worth it → depth≤2 |
| 12 | 200 / 400 | 1,169,123 | −21.7% | none |
| 13 | 100 / 200 | 1,031,592 | −30.9% | none (re-run reproduced exactly) |
| **14** | **50 / 100** | **915,081** | **−38.7%** | **none** |
| 15 | 25 / 50 | 851,006 | −43.0% | **DRIFT: startpos cp0→cp15 + bestmove b1c3→g1f3; bookexit1 cp35→cp40** → rejected; 50 is the drift cliff edge |

Cycle 14 per-position @d6 (all scores and bestmoves byte-identical to
baseline): startpos 28,388 (−55.3%), kiwipete 571,921 (−26.7%),
bookexit1 104,960 (−53.3%), bookexit2 103,550 (−50.7%), krk 9,652
(−37.5%), pawn_endgame 2,241 (−3.0%), tactical 94,369 (−51.8%).
Oracles: stalemate 475 nodes (vs 974) cp0 e6f7 identical; krk 9,652
(vs 15,438) mate3 e2f3 identical.

### Deep validation of the final config (margin 50/100) vs reference

Zero score/bestmove drift at every depth checked; savings grow with
depth:

| position | depth | ref nodes | futility nodes | Δ | score (both) | bestmove (both) |
|---|---|---|---|---|---|---|
| startpos | 7 | 600,631 | 180,620 | −69.9% | cp35 | e2e4 |
| kiwipete | 7 | 2,478,141 | 1,539,772 | −37.9% | cp45 | d5e6 |
| bookexit1 | 7 | 909,389 | 354,250 | −61.0% | cp45 | d4b3 |
| bookexit2 | 7 | 717,059 | 320,645 | −55.3% | cp−5 | b1c3 |
| tactical | 7 | 849,927 | 449,613 | −47.1% | cp10 | b1c3 |
| pawn_endgame | 7 | 4,176 | 4,092 | −2.0% | cp95 | e2e3 |
| krk | 7 (d5) | 15,438 | 9,652 | −37.5% | mate3 | e2f3 |
| stalemate | 7 | 1,662 | 776 | −53.3% | cp0 | e6f7 |
| startpos | 8 | 954,590 | 325,270 | −65.9% | cp0 | e2e4 |
| stalemate | 8 | 2,568 | 1,437 | −44.0% | cp0 | e6f7 |

Controlled A/B timing (kiwipete d6, alternating ref/candidate in one
script, 3 rounds): ref 780,305 nodes @ 1.17–1.21s; futility 571,921
nodes @ 0.96s (rounds 0–1; one round hit a load spike). Per-node nps is
~10% lower (the stand_pat eval per frontier node) but the 27% node
reduction wins in absolute time. nps under sibling load is noisy —
flagged, not decided on; the A/B rounds are the honest signal.

---

## Guards (final state)

- `cargo test --release`: **140 passed, 0 failed** (+4 integration),
  6 pre-existing `#[ignore]` deep perft tests; with
  `--include-ignored`: **145 + 4 passed, 0 failed**. Includes all
  mate/stalemate/stop oracles (`test_search_deep_mate`,
  `test_search_stalemate_at_horizon_is_a_draw`,
  `test_search_stop_flag`, `test_search_time_stop_keeps_last_completed_depth`,
  `stop_interrupts_infinite_search`, `new_go_discards_stale_result`).
- New test added in `src/main.rs` (repo convention):
  `test_search_futility_pruning_keeps_score_and_cuts_nodes` (kiwipete
  d5: score cp75 unchanged, nodes < 205,053 pre-futility count).
- `cargo clippy --release`: clean (0 warnings).
- `eval.rs` untouched; diff = `src/search.rs` (+61/−2) + `src/main.rs`
  (new test only). No bitboards, no deps, no unwrap/panic in non-test
  code.
- Stop-path correctness: pruned moves never recurse (no state
  touched); on stop, `negamax` returns 0 before any TT store, exactly
  as baseline; root keeps the last completed depth. Stop tests pass.
- Determinism: fixed seed zobrist + Vec TT; re-runs reproduce node
  counts exactly (verified on cycles 13/14 and the final build).

## Recommendation: KEEP futility pruning (margin 50/100, depth≤2); REVERT countermove and LMP

**KEEP** — futility pruning as implemented in `src/search.rs`:
−38.7% fixed-depth nodes at d6 (up to −70% per position at d7/d8),
zero score/bestmove drift on 9 positions × depths 6–8 including both
oracles, all 144 tests pass, clippy clean, absolute-time wins on
measured positions despite ~10% lower per-node nps.

**REVERT** — countermove heuristic (marginal, mixed sign) and LMP (7
variants, all chaotic: score drift and/or node explosions; worst
+13.2% nodes net). Both reported as negative results.

### Caveats and merge-time requirements (important)

1. **PVS interaction (E4-a) — required gate at merge.** Research
   survey §14: forward pruning must be disabled/tightened at PV nodes
   once PVS lands ("a scout node may prune, a PV node may not"). This
   implementation has no node-type gate (no PVS exists yet; all nodes
   are full-window). When E4-a merges, gate the futility condition on
   node type and re-run this log's bench + oracle sweep. Also consider
   the survey §2 hardening: never futility-prune the TT move or
   killers (currently they are ordered first, where alpha is lowest,
   so the condition rarely fires on them — measured drift is zero —
   but an explicit exclusion is cheap insurance).
2. **Margin 50 is below the classic range (100–300) and sits at the
   measured drift cliff** (25 drifts at d6). It assumes a quiet move
   gains ≤50cp — tactical quiet wins (forks) gaining more can be
   pruned when `stand_pat + 50 <= alpha`. Zero drift on the suite at
   d6–d8 is strong but not a proof; the **pookie gate (fixed-movetime
   MAE/games, run by the main agent in an exclusive window) is the
   final arbiter**. Conservative fallback if the gate regresses:
   margin 100/200 (cycle 13: −30.9% nodes, also zero drift, inside the
   classic range) — one-constant change.
3. **TT store policy change is part of the gene**: under any frontier
   pruning, Exact/Upper stores become unsound; this patch stores Lower
   or nothing when moves were pruned. Keep this if futility is kept;
   it slightly weakens TT cutoffs (Lower cuts less than Exact) and is
   already included in all measurements above.
4. **LMP negative result has a methodology caveat**: early LMP cycles
   counted all moves toward the threshold; cycle 16 retried with
   quiet-only counting (survey §3) and was worse (+13.2%). If the main
   agent wants LMP specifically, it needs tuning *together with*
   futility as one system (survey §14) — not as a standalone gene.
5. Combinations with siblings' genes (PVS, history, SEE) are untested
   here — per BASELINE_E4.md they are re-benched at merge time.
   Futility's condition is ordering-independent (unlike LMP's move
   count), which should compose better with E4-b history ordering.

### Files

- `src/search.rs` — futility pruning implementation (the KEEP)
- `src/main.rs` — one new test (futility score/node pin)
- `tools/e4d_oracle.sh` — untracked helper: oracle FENs via UCI sleep
  pattern (used every cycle)
- This log. No commit made (per instructions).
