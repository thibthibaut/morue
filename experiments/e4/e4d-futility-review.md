# E4-d REVIEW — futility pruning (independent adversarial review)

- Target: E4-d working-tree diff (`src/search.rs` +61/−2, `src/main.rs` +21 test only), worktree `/Users/thibaut/ws/morue-e4d` @ HEAD `3c3eb35`, implementer log `E4-LOG.md`.
- Reviewer role: adversarial independent reviewer (E4 batch). Local only; no remote access; no commit/push.
- Method note (rule compliance): the worktree source was kept strictly read-only — the only file created in the worktree is this review. All variant builds needed for the mandated reproductions (baseline HEAD, margins 200/150/100/25, an LMP re-implementation rig, a guarded-fix build) were made from copies under `/tmp/e4d-review/` (`base`, `m200`, `m150`, `m100`, `m25`, `lmp`, `m50guard`); the worktree's own `target/` was used only for `cargo build/test/clippy` and benching the as-is binary. Sibling worktrees were read only. Fixed-depth nodes/scores are deterministic and were trusted; nps/timing flagged, never decided on.
- Date: 2026-12-31. Reference binary: `/Users/thibaut/ws/morue-main-ref/moruesec`.

---

## VERDICT: MERGE WITH FIXES — confidence HIGH

Every implementer number I attempted to reproduce matched **exactly** (futility sweep, d6/d7/d8 tables, oracles, test pins, and 7/7 re-implemented LMP configs) — the log is honest and precise. The TT store policy under pruning is **sound** (full case analysis below). However, I found and **empirically reproduced one real defect at the kept margin (50)**: futility pruning can skip a quiet move whose child scores 0 as a draw (50-move rule / repetition / stalemate), producing a **904 cp score drift plus a bestmove change** on a legal position — and the documented fallback margin (100/200) does **not** mitigate it (verified). A small guard fixes it for +0.002% nodes (fix built and verified, see F1). Merge is conditioned on that fix (or explicit main-agent acceptance with an extended pookie gate), a pre-registration addendum (E4-d is not in BASELINE_E4.md), and the already-flagged PVS merge gate.

If the draw guard (F1) is refused: **DO NOT MERGE** at any margin — the fallback does not cover this failure mode.

---

## 1. Reproduction ledger (all fixed-depth, local, contention-immune)

Bench = `tools/search_eval.py bench --engine <bin> --depth D` (7 positions); oracles via the UCI sleep pattern (`tools/e4d_oracle.sh`). "base" = HEAD build from `git archive` in /tmp (matches the reference binary exactly — the log's "reference byte-identical to baseline" claim verified).

| Claim (E4-LOG.md) | Log value | Reviewer measured | Match |
|---|---|---|---|
| Baseline @d6 total | 1,492,019 | 1,492,019 (ref binary **and** HEAD build) | ✅ exact |
| Baseline per-position @d6 | 63,444 / 780,305 / 224,920 / 209,849 / 15,438(d5) / 2,311 / 195,752 | identical, scores+bestmoves identical | ✅ exact |
| Cycle 14 (margin 50) @d6 total | 915,081 (−38.7%) | 915,081 (−38.67%) | ✅ exact |
| Cycle 14 per-position @d6 | 28,388 / 571,921 / 104,960 / 103,550 / 9,652 / 2,241 / 94,369 | identical; all scores+bestmoves = baseline (zero drift) | ✅ exact |
| Sweep @d6: margin 200 | 1,169,123 (−21.7%), clean | 1,169,123 (−21.64%), zero drift | ✅ exact |
| Sweep @d6: margin 150 | 1,093,447 (−26.7%), clean | 1,093,447, zero drift | ✅ exact |
| Sweep @d6: margin 100 | 1,031,592 (−30.9%), clean | 1,031,592, zero drift | ✅ exact |
| Sweep @d6: margin 25 | 851,006 (−43.0%), **drift** | 851,006; drift reproduced exactly: startpos cp0→**cp15**, bestmove b1c3→**g1f3**; bookexit1 cp35→**cp40** | ✅ exact (cliff confirmed) |
| Deep validation @d7 (7 rows) | e.g. startpos 600,631→180,620 (−69.9%) cp35 e2e4; kiwipete 2,478,141→1,539,772; bookexit1 909,389→354,250; bookexit2 717,059→320,645; tactical 849,927→449,613; pawn_endgame 4,176→4,092; krk 15,438→9,652 | all 7 rows identical, zero score/bestmove drift | ✅ exact |
| @d8 | startpos 954,590→325,270 (−65.9%) cp0 e2e4 | exact; plus full-suite @d8 (my extra data): kiwipete 5,344,247→3,285,452 cp25 d5e6; bookexit1 9,050,605→4,523,344 cp20; bookexit2 2,149,114→923,174 cp−10; tactical 2,750,272→1,220,674 cp5; pawn_endgame 5,950→5,866; krk 15,438→9,652 — **zero drift on all 7** | ✅ exact |
| Oracles @d6 (sleep pattern) | stalemate 974→475 cp0 e6f7; krk 15,438→9,652 mate3 e2f3 | 974→475 cp0 e6f7; 15,438→9,652 mate3 e2f3 | ✅ exact |
| New test pins (main.rs:1717) | kiwipete d5: 205,053 → 105,231 nodes, cp75 both | 205,053 cp75 (base) / 105,231 cp75 (E4-d) | ✅ exact |
| `cargo test --release` | 140 passed + 4 integration, 6 ignored | 140 + 4 passed, 6 ignored, 0 failed | ✅ exact |
| `--include-ignored` | "145 + 4 passed" | **146 + 4** passed, 0 failed (140+6=146; log's 145 is an off-by-one) | ⚠️ NIT (see F6) |
| `cargo clippy --release --all-targets` | clean | 0 warnings | ✅ |
| LMP negative results (honesty check) | inert=baseline; c3 800,679; c4 1,472,346; c6 1,414,832; c7 1,415,215; c8 1,479,626; c16 1,688,676 (+13.2%) | **7/7 reproduced exactly** by independent re-implementation in `/tmp/e4d-review/lmp` (see §5) | ✅ exact |

Countermove (cycles 1–2) was **not** independently re-implemented (its ordering-band semantics are underdetermined by the log; exact reproduction would require guessing implementation details). Scoping note in §5.

---

## 2. Findings

### F1 — MAJOR: futility can prune a quiet move that scores 0 as a draw (50-move rule / repetition / stalemate) — reproduced 904 cp drift + bestmove change at the kept margin

**Code.** The prune guards at `src/search.rs:321-341` cover only: depth ≤ 2 (321), not a capture and not a promotion (322-323), not in check (325), and not giving check (332-338). There is **no guard for "child is a draw"**. The condition at `src/search.rs:329` (`stand_pat + FUTILITY_MARGIN * depth <= alpha`) fires whenever the side to move is statically losing enough relative to the current alpha — including when `alpha < 0`.

**Mechanism trace.** A quiet non-promotion move M whose child scores 0 for the side to move — (i) 50-move rule: `is_draw` (`src/search.rs:530-541`) returns 0 when `halfmove_clock >= 100`; (ii) repetition: child key in search path → 0; (iii) stalemate: terminal check returns 0 (`src/search.rs:246-249`, quiescence equivalent) — would raise alpha to 0 whenever alpha < 0. Futility skips M whenever `stand_pat + 50*depth <= alpha < 0`, so the node returns a losing score instead of the draw. The gives-check guard does not help (draw moves give no check); the in-check guard does not help.

**Empirical proof (kept config, margin 50).** FEN `3q2k1/8/8/8/8/1r6/P7/7K w - - 97 1` (white Kh1+Pa2 vs black Qd8+Rb3+Kg8, halfmove clock 97; python-chess: `is_valid()=True`; line verified with python-chess: 1.Kh2 (clock 98) → black has 38 legal moves, all quiet → e.g. Qd7 (clock 99) → Kg2 → clock 100, `is_fifty_moves()=True`):

| depth | baseline (HEAD) | E4-d margin 50 | margin 100 | margin 200 |
|---|---|---|---|---|
| d3 | **cp 0, bestmove h1h2** (finds the 50-move draw) | **cp −904, a2b3** | cp −904, a2b3 | cp −904, a2b3 |
| d4 | **cp 0, h1h2** | **cp −904, a2b3** | cp −904, a2b3 | cp −814, h1g1 |
| d5/d6 | cp 0, h1h2 | cp 0, h1h2 (agrees) | — | — |

At d3/d4 the drawing king move lands exactly on a depth-1/2 frontier node and is pruned; at d5/d6 the draw is found one ply earlier at a depth-3 node where futility is inactive — so the defect is **depth-parity dependent**, which means iterative deepening in real time can land on a bad parity. Baseline's cp0 is correct under the engine's own draw rules (`test_search_fifty_move_draw` exists); E4-d misses a drawn position in a lost endgame — exactly the situation where draw detection decides game results.

**The documented fallback does not mitigate this.** Margin 100 and 200 builds drift identically (table above) — the margin would have to exceed `alpha − stand_pat` (≈500 cp here), which no reasonable futility margin does. Only an explicit draw guard fixes it.

**Repetition / stalemate.** Same child-scores-0 code path. Repetition: not triggered in my constructions (the winning side avoids shuffle lines; perpetual-check moves give check and are already guarded) — plausible but unproven. Stalemate: a stalemate child returns 0 via the terminal check, **not** via `is_draw`, so even the fix below does not cover it (residual, rarer; covering it needs a child legal-move gen, costlier).

**Fix — built and verified** (`/tmp/e4d-review/m50guard`, worktree untouched): before pruning, skip the prune when the child is a draw:

```rust
let child_is_draw = child.halfmove_clock() >= FIFTY_MOVE_LIMIT
    || self.path.contains(&child.key())
    || child.has_insufficient_material();
if !gives_check && !child_is_draw { pruned_any = true; continue; }
```

Result: trap FEN d3/d4/d5 → **cp 0, h1h2** (matches baseline exactly); bench suite @d6 → **915,099 nodes vs 915,081 unguarded (+18 nodes, +0.002%)**, all scores/bestmoves unchanged. Recommend adopting this guard plus a regression test using the trap FEN. (Note: `self.path` still holds the current node as last element at that point, and a move always changes the key, so a full-path `contains` is the correct repetition test here.)

### F2 — MAJOR (process): E4-d is not pre-registered

`BASELINE_E4.md` (committed at `3c3eb35`) pre-registers **only E4-a (PVS), E4-b (history), E4-c (SEE)**. `grep -rn "E4-d\|futility"` over `BASELINE_E4.md`, `EXPERIMENTS.md`, `PLAN.md`, `METRICS.md`, `experiments.jsonl` returns **0 hits**. The batch acceptance rule requires a "pre-registered target improvement"; for E4-d no target or guards exist, so the −38.7% is being compared against nothing pre-committed. The main agent should add a BASELINE_E4.md addendum for E4-d (target, guards, margin-selection rule) before merge — retroactively pre-registering the guard set actually used (not-in-check, not-giving-check, sound TT stores, **plus the draw guard from F1**).

### F3 — MAJOR (methodology): margin 50 was selected post-hoc on the same suite used to validate it; the margin sits below the eval's own quiet-move swing bound

- **Selection = validation set.** The sweep picked 50 as "the most aggressive drift-free setting on the bench suite"; the d7/d8 "deep validation" reuses the same 7 (+2 oracle) positions. No held-out positions anywhere. One notch down (25) drifts (reproduced exactly, §1). This is the cherry-picking pattern the review protocol asks me to flag: the zero-drift claim is validated on the data that selected the hyperparameter.
- **Principled bound violated at depth 1.** `stand_pat` is the static eval (`evaluate_side_to_move`, `src/search.rs:327-328`); the margin assumes a quiet move gains ≤ 50 cp at depth 1. Computed directly from the `eval.rs` piece-square tables, the maximum static-eval delta of a **single quiet move** is **+55 cp** (knight a1→b3; knight table spans −50..+20; next: king middlegame +40, pawn +40, bishop +30, queen +25, rook +10). So at depth 1 the margin (50) is below the eval's own maximum one-move swing: whenever `alpha ∈ [stand_pat+50, stand_pat+55]` and quiescence does not refute the move, a pruned quiet move would have raised alpha. Narrow window, zero occurrences on the suite — but it is a measured coincidence, not a bound. Margin 100/200 exceeds the +55 bound at depth 1 (and 200/400 at depth 2 covers one-move material gains up to a rook).
- Recommendation: decide the margin on **held-out** data (pookie MAE set), or ship 100/200 (−30.9% nodes, still far beyond the −10% class target of the registered siblings) — noting the fallback does not fix F1.

### F4 — MINOR: the new test would not catch the cliff it is meant to pin

`src/main.rs:1717-1737` (`test_search_futility_pruning_keeps_score_and_cuts_nodes`) asserts kiwipete d5 `score == 75 && nodes < 205_053`. Verified: at **margin 25**, kiwipete d5 = cp75 / 104,955 nodes → **the test stays green while startpos drifts** (cp15, g1f3). It pins only a position where drift does not appear. Also: (i) the node bound is one-sided (`< 205_053`) although the log claims exact determinism — pin `== 105_231`; (ii) no test exercises the `pruned_any` TT store policy (F-a below) — a regression to Exact/Upper stores under pruning would not be caught; (iii) no draw-trap regression test (F1). Pre-existing oracles are untouched ✅ (diff adds one test only; `eval.rs` untouched ✅).

### F5 — MINOR: log imprecisions

- "No PVS exists yet; all nodes are full-window" (E4-LOG caveat 1) is imprecise: null-move subtrees already search with a **null window** (`src/search.rs:289`, `-beta + 1`), and futility runs inside them whenever the null child has depth ≥ 1 (parent depth ≥ 4). Empirically zero drift, but the E4-a merge gate should reason about scout nodes generally, not only future PVS scouts.
- Countermove gene explored only **2 cycles** (vs LMP's 8) before rejection. The rejection is low-stakes (marginal −0.5…−1.0%, mixed sign, extra state), but it should be recorded as "not worth the merge surface", not as a proven negative; a `@400`-on-top-of-futility combo was considered and skipped by the implementer.

### F6 — NIT: test-count arithmetic in the log

Log says "with `--include-ignored`: 145 + 4 passed"; measured **146 + 4** (140 non-ignored + 6 ignored + 4 integration, 0 failed). Substantive claim (all green) verified; the 145 is an off-by-one.

---

## 3. Requested traces (a)–(f) — results

**(a) TT store soundness under pruning — VERIFIED SOUND (no finding).** Case analysis of `src/search.rs:374-385` plus the in-loop cutoff store at 357-360:
1. `pruned_any && best_move.is_some()` → stores `Flag::Lower` with value `alpha` = the max **searched** score. True value v = max over all moves ≥ max searched score, so "v ≥ alpha" is a valid lower bound even though a pruned move could have scored higher. ✅
2. `pruned_any && best_move.is_none()` → stores **nothing**. Correct: an Upper store would claim v ≤ alpha while a pruned move could have raised alpha (unsound); nothing is the only sound choice. ✅ (This is exactly what the code does — the `else if alpha <= alpha_orig` Upper branch is unreachable when `pruned_any`.)
3. Beta cutoff inside the loop → stores `Lower(beta)` regardless of `pruned_any`: a searched move scored ≥ beta, so v ≥ beta holds no matter what was pruned. ✅
4. Unpruned paths (Exact / Upper) unchanged from baseline. ✅
Probe side (`src/search.rs:256-266`): Lower raises alpha, cutoff returns the bound — valid fail-hard usage; a Lower stored under pruning is weaker than the Exact baseline would store (fewer future cutoffs) but never wrong. Mate scores on the new Lower path go through the same `store_score`/`probe_score` ply normalization as the pre-existing Exact path (`src/tt.rs`) ✅; depth-preferred replacement unaffected ✅. The weakening (Lower-instead-of-Exact, nothing-instead-of-Upper) is acknowledged in log caveat 3 and included in all measurements. Independently confirmed real: my LMP rig reproduced the log's cycle-6→7 store-policy delta exactly (1,414,832 unsound-stores → 1,415,215 sound-stores).

**(b) stand_pat and margin direction — CORRECT.** `stand_pat` is the **static eval**, not a quiescence result (`evaluate_side_to_move`, `src/search.rs:327-328`, defined at 571-577: White-perspective eval negated when Black to move). Alpha is side-to-move perspective (negamax), so `stand_pat + margin*depth <= alpha` has the correct direction for the side to move; margin scales 50/100 at depth 1/2 as claimed. Lazy per-node computation ✅. See F3 for the margin-size critique.

**(c) gives-check guard — CORRECT.** `child.is_square_attacked(enemy_king_sq, board.turn())` (`src/search.rs:332-338`) is exactly `is_in_check(&child)`: same primitive (`board/mod.rs:245-247` → `attackers_to`), and the enemy king square is invariant under our own move (cached per node, comment accurate). Discovered checks and castling rook-swings are detected because the test runs on the **child** position. `None` king → `false`, consistent with `is_in_check`'s `None → false` (`src/search.rs:579-585`). En passant never reaches the prune path at all because `is_capture` **includes** en passant (`board/mod.rs:365-367`) — verified in code; ep discovered-check is thereby double-protected. Cost: one attack test per margin-passing candidate plus one static eval per node (lazy) — the log's ~10% per-node nps drop is contention-flagged and was not decided on, per protocol ✅ (I did not re-measure timing; siblings were loading the machine).

**(d) margin-50 cliff — REPRODUCED exactly** (§1: 25 drifts with the exact logged values; 50 clean on suite @d6/d7/d8). Fragility assessment in F3: post-hoc selection on the validation set, one-notch cliff, and margin below the eval's +55 cp max quiet swing. The implementer's own flagging of the cliff and the fallback is honest — but the fallback does not cover F1.

**(e) node-type gating — CONFIRMED ABSENT, merge gate required.** `negamax`'s signature is unchanged (`src/search.rs:230-237`); the futility condition at 321 applies at **every** negamax node (root has its own loop and is never pruned ✅). Nuance: null-move subtrees already use null windows (289) and futility runs inside them today (F5). At the E4-a merge: gate futility on node type (PV full-window vs scout), exclude the TT move and killers from pruning (E4-a gives killers full windows, so pruning them at PV nodes would be newly damaging), and re-run this log's sweep + oracles. The implementer's caveat 1 says the same — endorsed.

**(f) stop paths under pruning — VERIFIED CLEAN.** Pruned moves `continue` at `src/search.rs:341` **before** `path.push` (343), before recursion, before killer updates, before any TT access — no state touched, no node counted. After every recursion, `if self.stopped { return 0; }` (347-349) fires **before** both the cutoff store (357-360) and the final store (374-385), so a stopped search never stores. Root returns `None` on stop, keeping the last completed depth (unchanged). Pruned moves not incrementing `nodes` leaves the clock-check cadence unchanged in node terms (checks every 4096 entered nodes; pruning only reduces work per node). Stop tests pass: `test_search_stop_flag`, `test_search_time_stop_keeps_last_completed_depth`, `stop_interrupts_infinite_search`, `new_go_discards_stale_result`. State hygiene: the diff adds **no** `Searcher` state (all loop-local) → `ucinewgame` reset unaffected (TT cleared at `src/uci.rs:92-95`; killers are per-search) ✅. Zobrist/key code untouched ✅. MAX_PLY: no new ply-indexed state ✅. Null-move (depth ≥ 3, `src/search.rs:278`) and futility (depth ≤ 2) are mutually exclusive at a node ✅. Mate scores: pruning cannot remove a faster mate — any mating move gives check and is guarded; when alpha is already a winning mate score, pruned quiets cannot produce a faster mate (they would have to give check) ✅; when alpha is a losing mate score the margin condition cannot fire (|stand_pat| ≪ MATE_SCORE) ✅.

---

## 4. Repo philosophy & test quality

- Array board kept; no bitboards; no new dependencies (`Cargo.toml` untouched); no `unwrap`/`panic` in the diff (only `get_or_insert_with`/`match`); tests live in `main.rs` per convention; `eval.rs` untouched (this is a search experiment) ✅. Diff is confined to `src/search.rs` + one test in `src/main.rs` ✅. Comments are accurate and document the sweep ✅.
- Test quality: see F4 (new test misses the cliff; one-sided bound; no store-policy test; no draw-trap test). Pre-existing oracles (mate/stalemate/stop/draw/TT/normalization) untouched and all green ✅. Note the pre-existing `test_search_stalemate_at_horizon_is_a_draw` exercises the stalemate-save move only at the **root**, where futility never applies — it does not cover the F1 frontier-node case.

---

## 5. Honesty check on the reverted genes

**LMP — negative result is REAL (7/7 exact reproductions).** I re-implemented LMP from the log's description in `/tmp/e4d-review/lmp` (move-count pruning with the same guards and store policy) and reproduced, at @d6: inert build = 1,492,019 (baseline exactly ✅); cycle 3 (depth≤2, count all, first 4) = **800,679** with drift startpos cp45+g1f3 / kiwipete cp−10 / bookexit1 cp20 / bookexit2 cp−35 — all four exact ✅; cycle 4 (depth≤1) = **1,472,346** with bookexit1 +21.4% / bookexit2 +8.5% / tactical +24.5% (log: +21/+8.5/+24.5) ✅; cycle 6 (depth==2, unsound stores) = **1,414,832** ✅ and with sound stores = **1,415,215** = the log's cycle 7 exactly ✅ (confirming the 6→7 store-policy delta is real and that early cycles ran with the unsound store policy, as the log implies); cycle 8 (first 8) = **1,479,626** with bookexit1 +1.4% / tactical +87.0% ✅; cycle 16 (quiet-only count) = **1,688,676** (+13.2%) with bookexit1 +105.2% cp10 / tactical +88.0% cp−10 / startpos bestmove change ✅. The "chaotic, whack-a-mole" characterization is accurate — my rig reproduced node *increases* on the same positions. Not abandoned early, not fabricated.

**Countermove — not independently re-implemented** (scope note, F5): the log's band semantics (+400 below killers / +600 above, lookup via `move_score`) are underdetermined (stacking with killer band, interaction with `prioritize` order), so an exact reproduction would require guessing. Its 2-cycle exploration is thin, but the rejection is low-stakes and the reported numbers are internally consistent. Recommend the main agent record it as "not worth the merge surface" rather than "proven negative".

---

## 6. Merge risk (sibling diffs read; textual AND semantic)

| Sibling | State | Textual conflict with E4-d | Semantic interaction |
|---|---|---|---|
| **E4-a PVS** | uncommitted, `src/search.rs` hunk `@@ -290,11 +290,42` | **Certain** — same loop region as E4-d's hunks (`@@ -291,8`, `@@ -316,8`); both rewrite the move loop body and the area after `let mut best_move = None` | **High.** Must gate futility on node type at merge (PV vs scout); E4-a gives killers full windows → exclude TT move + killers from futility; re-run sweep+oracles. Stop interplay OK (E4-a checks `!stopped` before re-search; E4-d stores nothing on stop). |
| **E4-b history** | committed `b7cbec9`; `src/search.rs` hunks incl. `@@ -305,6 +342,10` (loop header) and `@@ -49,6` (consts, adjacent to E4-d's const block at lines 43-56); also `uci.rs`, `main.rs` | **Likely** (loop-header insertion point coincides with E4-d's declarations; const regions adjacent) | Ordering changes the alpha trajectory → futility decisions change → re-bench combinations. Futility's condition is score-based (ordering-independent) ✅ composes better than LMP. E4-d adds no state, so E4-b's ucinewgame reset is unaffected. |
| **E4-c SEE** | committed `ff07b10`; `src/search.rs` hunks `@@ -379,6 +380,24` (immediately after E4-d's store block 374-385) and `@@ -547` (move_score); `board/mod.rs` +220 | **Possible** at the store-block region; `main.rs` test region | Quiescence capture pruning (V2) and SEE capture ordering change child scores and alpha trajectory → re-bench. E4-d relies on board API (`make_move`, `is_capture`, `is_square_attacked`, `king_square`) that E4-c/E4-e modify internally — re-verify guard semantics after they land (E4-c itself notes "re-perft after E4-e board merge"). |
| **E4-e make/unmake** | uncommitted; `board/mod.rs` +304/−65, `main.rs` +99; `search.rs` untouched in final state | Clean for `search.rs`; `main.rs` test-module conflicts possible (all siblings add tests there) | If make_move becomes in-place make/unmake, E4-d's per-candidate `let child = board.make_move(&m)` + child-position guard must be adapted. E4-e claims identical nodes/scores (semantics-preserving) → E4-d numbers should carry; re-bench to confirm. Merge-order matters. |

All four siblings also add tests to `src/main.rs`'s `mod tests` — expect textual conflicts there regardless of search.rs outcomes.

---

## 7. What the pookie @200ms gate must check

1. **MAE vs lichess cloud evals on a HELD-OUT position set** (not the 7 bench positions), explicitly including: high-halfmove-clock positions (clock ≥ 90) and lost-endgame shuffles (**F1 lives there** — the standard suite starts at clock 0 and structurally cannot see this defect), repetition-heavy lines, and tactical quiet-win (fork-without-check) positions (**F3**).
2. **Fixed-movetime score/bestmove drift vs the reference binary** on that same held-out set (the fixed-depth identity sweep is necessary but not sufficient — F1 is depth-parity dependent).
3. **Bullet games** — draw detection in lost endgames changes game results (win/loss vs draw), which MAE alone may not surface.
4. **Absolute-time A/B in the exclusive window** — per-node cost of the lazy stand_pat eval + gives-check attack test (log claims ~10% lower per-node nps, node reduction wins in absolute time; I did not verify timing under sibling load, per contention rules).
5. After any sibling combination lands (especially E4-a PVS, E4-c SEE quiescence pruning): re-run the d6-d8 identity sweep + oracles + the F1 trap FEN as a regression test.
6. Confirm the margin decision (50 vs 100/200) on the held-out data — see F3.

---

## 8. Conditions for merge (summary)

1. **F1 draw guard** (verified fix in §2, +0.002% nodes) + regression test with FEN `3q2k1/8/8/8/8/1r6/P7/7K w - - 97 1`. If refused → DO NOT MERGE (fallback margins verified not to mitigate).
2. **F2** BASELINE_E4.md addendum pre-registering E4-d's target/guards (batch acceptance rule requires it).
3. **F3** margin decided on held-out data (pookie gate) or ship 100/200.
4. **F4** test strengthening: pin exact node count (== 105,231), add startpos d6 (cp0/b1c3) and bookexit1 pins so the cliff is caught, add a store-policy-under-pruning test.
5. **E4-a merge gate** (node-type gating + TT-move/killer exclusion) — implementer caveat 1, endorsed.
6. Re-bench all sibling combinations per BASELINE_E4.md contention rules.

---

## Appendix — reproduction commands and rig locations

- Worktree (as-is, margin 50): `cargo build --release && cargo test --release && cargo clippy --release --all-targets` in `/Users/thibaut/ws/morue-e4d`; bench: `~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine target/release/moruesec --depth {6,7,8}`; oracles: `bash tools/e4d_oracle.sh target/release/moruesec 6`.
- Reference: same bench against `/Users/thibaut/ws/morue-main-ref/moruesec`.
- Variant rigs (copies; worktree untouched): `/tmp/e4d-review/base` (HEAD via `git archive`), `/tmp/e4d-review/m{200,150,100,25}` (FUTILITY_MARGIN sed'd), `/tmp/e4d-review/lmp` (LMP re-implementation, parameterized `LMP_MODE`/`LMP_QUIET_ONLY_COUNT`/`LMP_THRESHOLD`), `/tmp/e4d-review/m50guard` (F1 fix). A/B probe scripts: `/tmp/e4d-review/ab_fens.sh`, `/tmp/e4d-review/ab2.sh`.
- PST swing computation: from `src/eval.rs` tables (knight max single-move delta +55 cp at a1→b3; full per-piece maxima: knight 55, king-MG 40, pawn 40, bishop 30, queen 25, rook 10, king-EG 5).
