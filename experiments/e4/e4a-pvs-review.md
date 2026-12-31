# E4-REVIEW — E4-a (PVS) — independent adversarial review

- Worktree: `/Users/thibaut/ws/morue-e4a` (branch `e4-a`, base main @ ebfe1bd, diff **uncommitted**: `src/search.rs` +32/−1 only)
- Implementer log: `/Users/thibaut/ws/morue-e4a/E4-LOG.md`; pre-registration: `BASELINE_E4.md` §E4-a (read-only from `/Users/thibaut/ws/morue/BASELINE_E4.md`)
- Reviewer: independent adversarial reviewer. Date: 2026-12-31. Read-only on source; no commit/push; local machine only; never touched the remote gate machine; all scratch work in `/tmp/e4a-review/`, `/tmp/e4a-instr/`, `/tmp/e4a-v1/`, `/tmp/e4a-refpert/`, `/tmp/merge-test/` (outside the worktree).
- Pre-registered target: bench nodes **−10% or more @d8** with **byte-identical scores+bestmoves** vs reference (identity sweep d6–d8 on bench + stalemate + KRK). Guards: oracle suite unchanged; eval.rs untouched; stop-path correctness (a stopped scout must never be used).

---

## VERDICT

**SAFE TO MERGE (standalone, V2 exactly as in the worktree)** — with three merge-time conditions (M1–M3, §7) that belong to the combination/gate step, not to this diff alone.

**Confidence: HIGH** on implementation correctness (every pre-registered number independently reproduced byte-exactly; the scout/TT-flag/stop-path claims verified by my own instrumentation in a /tmp scratch copy, not just by reading; the one out-of-suite identity counterexample I found was proven to be the pre-existing ordering-noise floor, not a PVS defect, via a perturbation control on the reference engine itself). **MEDIUM** on the strength claim at @200ms (gains scale with depth: −5.0% @d6, −7.8% @d7, −14.4% @d8; the gate decides).

No BLOCKER. 2 MAJOR (both process/gate-risk, neither a code defect), 3 MINOR, 3 NIT.

**What the pookie @200ms gate must check** (detail in §8): MAE within the Amendment-A4 band; score-delta *distribution* vs reference interpreted against the ~2% out-of-suite noise floor (do **not** gate on bestmove identity); depth reached @200ms; mate/oracle positions exact; warm-TT drift over a game.

---

## 1. Empirical reproduction (independent, this review)

All commands run locally in the worktree (cargo writes only `target/`); bench via `~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth N` against `/Users/thibaut/ws/morue-main-ref/moruesec`.

| check | implementer claim | this review | result |
|---|---|---|---|
| `cargo test --release` | 139 passed / 0 failed / 6 ignored + 4/4 uci_cli | 139 / 0 / 6 + 4/4 | **match** |
| `cargo clippy --release --all-targets` | clean | 0 warnings | **match** |
| eval.rs untouched; diff scope | `src/search.rs` only, +32/−1 | `git diff --stat`: search.rs only, 32 insertions, 1 deletion | **match** |
| bench d6 total | 1,492,019 → 1,416,898 (−5.0%) | reproduced **exactly, every cell** | **match** |
| bench d7 total | 5,574,761 → 5,141,687 (−7.8%) | reproduced **exactly, every cell** | **match** |
| bench d8 total | 20,270,216 → 17,349,242 (**−14.4%**) | reproduced **exactly, every cell** | **match — target −10% MET** (aggregate reading per E3-b amendment A2) |
| 21 bench cells score+bestmove identity | byte-identical | verified cell-by-cell: all 21 identical (score and bestmove) | **match** |
| stalemate FEN `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` | cp0 e6f7 all depths; nodes 974/1,662/2,568 → 945/1,611/2,487 | reproduced exactly (UCI sleep pattern) | **match** |
| KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1` | mate3 e2f3 all depths; 15,438 → 16,199 (+4.9%) | reproduced exactly (stops at depth 5, mate found) | **match** |
| V1 fallback source authentic | `e4a-raw/search-v1.rs.txt` | rebuilt in /tmp; V1 d6 bench reproduces the log's V1 column exactly (incl. krk 16,218) | **match** |
| scout activity instrumentation | kiwipete d6 84,253→425→46; startpos d8 284,986→2,363→120; tactical d8 643,524→4,573→129; stalemate d8 1,225→19→2 | **my own instrumentation** (independent counters, /tmp copy): identical numbers in all four cases | **match** |
| null-window Exact stores | 0 across suite + d8 searches | my instrumentation: `null_exact=0` in every run (suite, 4 big d8 searches, stopped searches, and the diverging FEN of §5) | **match** |
| instrumented builds unperturbed | node counts identical | my instrumented build reproduces uninstrumented counts exactly (737,280 / 4,919,861 / 779,438 / 2,185,696 / 2,487) | **match** |
| stopped scouts exercised | 8 in suite, tests green | my instrumentation: `stopped_scout` = 1–4 in the time-limit/stop tests; all stop-consistency tests green; UCI `go infinite`+`stop` spot-check clean (depth 9, bestmove e2e4) | **match** |
| self-play 8/8 vs greedy | sanity | **not re-run** (movetime-based, load-noisy under sibling build, not a pre-registered gate) — flagged, not decided | noted |
| nps columns | noisy | noisy under sibling load; not used for any conclusion | noted |

Per-position @d8 (ref → V2, all reproduced): startpos 954,590→737,280 (−22.8%); kiwipete 5,344,247→4,919,861 (−7.9%); bookexit1 9,050,605→7,842,889 (−13.3%); bookexit2 2,149,114→1,641,981 (−23.6%); krk 15,438→16,199 (**+4.9%**); pawn_endgame 5,950→5,336 (−10.3%); tactical 2,750,272→2,185,696 (−20.5%). Per-position spread honestly disclosed in the log; the target reads on the suite total per the E3-b A2 precedent (BASELINE_E3.md §5), which this review accepts for consistency across the batch.

---

## 2. Correctness trace (a): the scout re-search condition — CORRECT

Code: `src/search.rs:313-328` (full-window dispatch), `:321-327` (scout + re-search condition `!self.stopped && scout > alpha && scout < beta`), `:333-341` (cutoff branch).

Key structural fact (proved, then confirmed empirically): **at a null-window node (beta == alpha+1) the PVS code is behaviorally identical to plain alpha-beta** — the scout call `(-alpha-1, -alpha)` equals the full-window call `(-beta, -alpha)`, and the re-search condition is unreachable for integer scores (no integer strictly inside a width-1 window). All PVS behavior change is confined to nodes with window width ≥ 2. I traced every path by which a scout value is used directly (no re-search):

- **scout ≤ alpha (fail-low skip)**: the child failed high in the null window, which proves true child value ≥ −alpha, i.e. move value v ≤ alpha — skipping is sound. (Child fail-high returns are clamped to the child's beta = −alpha, so scout == alpha exactly; TT-Lower cutoffs return s ≥ beta_c giving scout ≤ alpha, also sound.)
- **alpha < scout < beta (re-search)**: re-search is a fresh full-window call `(-beta, -alpha)`; the scout's fail-low stored an Upper bound at the child that tightens the re-search window to exactly the already-proven bound — sound, and (verified in instrumentation) re-searches are rare (120 at startpos d8 vs 2,363 scout fail-highs; the `scout < beta` half avoids ~95% of would-be re-searches, matching the log).
- **scout ≥ beta (direct cutoff, stores `Flag::Lower(beta)` at :340)**: every reachable path yields a valid *lower* bound on v, so the cutoff and the Lower store are sound: (i) child TT-Upper cutoff (child Upper flag ⇒ v ≥ scout ≥ beta); (ii) child TT-Exact cutoff (exact); (iii) MAX_PLY raw-eval return — unclamped in both REF and V2, so the parent makes the *identical* cutoff decision as the reference would (pre-existing heuristic class, not PVS-specific); (iv) terminal mate score (exact, huge); (v) draw return 0 (exact; cutoff only when beta ≤ 0, and 0 ≥ beta holds). At a null-window parent, scout ≥ beta can only arise with scout window == full window, i.e. identical to reference behavior. Empirical: `scout_cut` = 2,243 (startpos d8), 5,313 (kiwipete d8), 4,444 (tactical d8) — all go through the same cutoff branch as full-window cutoffs, storing Lower(beta), never Exact.
- **Mate scores through the scout window**: no overflow reachable (`-alpha-1` with |alpha| ≤ INF = 1e9; mate scores ~1e6); mate scores compare correctly through the condition; TT mate normalization (store_score/probe_score, tt.rs) applies at every store with the storing ply.

## 3. Correctness trace (b): TT store flags from null-window nodes — CORRECT (proved + independently instrumented)

Claim: scout (null-window) nodes store only Lower/Upper, never Exact. Proof: at a width-1 window, (1) the TT probe cannot raise alpha or lower beta without an immediate cutoff return (any integer raise/lowering crosses the window edge); (2) in the loop, `score > alpha` implies `score ≥ beta`, and the cutoff branch (:333) is checked first and returns — so `best_move` is never set and alpha never rises at a null-window node; (3) the end-of-loop Exact store (:351-353) is therefore unreachable, and the fail-low path stores Upper (:354-356); (4) by induction the *entire* scout subtree is null-window (null-move calls inside it are also width-1; quiescence makes no TT stores at all), so no Exact store exists anywhere under a scout. My independent instrumentation (counters on window-width-at-loop-start × store flag, /tmp copy) confirms: **null_exact = 0** across the whole oracle suite, four big d8 bench searches, all stopped searches, and the out-of-suite diverging position of §5; null-window nodes stored only Upper (e.g. 10,583 at startpos d8) and Lower (39,633). The log's "4 tight-window Exact stores in the suite" (full-window `(-INF, beta)` nodes where alpha rose to beta−1 mid-loop) are a different, pre-existing class; the mechanism claim behind them — a directly-used scout score never reaches `score > alpha` (it either fails to raise or takes the cutoff branch first) — I verified in the code (:322-343 ordering) and it holds.

## 4. Correctness trace (c): stop paths — CORRECT (proved + exercised empirically)

- The re-search guard `!self.stopped` (:322) prevents re-searching a stopped scout; the post-`path.pop()` check `if self.stopped { return 0; }` (:330-332) runs **before** the killer update (:334-337), the TT store (:340), and the alpha raise (:343-345) — a stopped scout's meaningless score never raises alpha, never stores, never updates killers. A stopped re-search is caught by the same check. `enter_node` (:451-453) returns before any store at node entry.
- Path balance on stop: push/pop pairs are balanced at all three call sites (move loop :319/:329, null-move :276-278, quiescence :433-435) — the pop precedes the stopped check everywhere, so repetition detection (`is_draw`) never sees a corrupted path, even mid-abort.
- Empirical: my instrumentation recorded `stopped_scout` = 1–4 inside the time-limited tests (`test_search_time_limit`, `test_search_time_stop_keeps_last_completed_depth`, `test_search_stop_flag`) with all tests green — the stop genuinely fires inside scouts and the results stay consistent (the stop-consistency test compares a stopped search against a fresh search at the completed depth: identical move+score). UCI-level `go infinite` → `stop` spot-check (sleep pattern): clean `info depth 9 … bestmove e2e4`. Integration tests `stop_interrupts_infinite_search`, `new_go_discards_stale_result` pass.
- State hygiene: PVS adds no persistent state; killers are per-`Searcher` (fresh each `go`), TT is cleared on `ucinewgame` (uci.rs:88-91) — verified by reading; no new reset surface introduced.

## 5. Identity is empirical — counterexample hunt (task e): FOUND, determined to be TT-ordering noise, NOT a bug

I fuzzed beyond the registered suite: 160 random middlegames (two seeds) at d6, fresh TT per position (bench protocol), REF vs V2; plus 48 warm-TT searches (TT persists across moves, real-game protocol).

- **Cold-TT, seed 777, 100 positions: 2 mismatches.** (i) `rn1q1br1/p4kpp/2p5/1p4P1/2p1p1bP/6PN/PPK1P3/RNBQ1B1R w - - 2 15`: REF cp1055/d1d8 vs V2 cp1040/d1d8 at d6 (score-only, 15cp) — **converges at d7/d8** (both cp1080, cp1090, same bestmove). (ii) `r1b1kb2/p1qp2p1/8/1p5R/2n5/3P4/PP4P1/1R2KB2 w - - 0 20`: REF cp−1120/d3c4 vs V2 cp−1065/h5b5 at d6 (score **and** bestmove, 55cp).
- **Perturbation control (decisive):** I built the *reference* code (pre-PVS, from `git show HEAD:src/search.rs`) with a benign tie-break reversal in `order_moves` (pure ordering-heuristic change, no semantic change, no PVS). On mismatch (ii) it reproduces **exactly V2's divergence** (cp−1065, h5b5 at d6 and d7), and on the same 100-position seed it produces the **same 2/100 mismatch rate** (same FEN #26, plus an equal-score bestmove tie flip). Conclusion: the divergence class is the engine's **pre-existing ordering/TT-content sensitivity** (hybrid fail-soft semantics: TT probe returns treated as exact, MAX_PLY raw-eval returns, null-move heuristic — all pre-existing, all firing at different nodes when visitation order changes). PVS changes visitation order hence TT contents; any ordering change does the same. This is not a PVS logic defect — my path-by-path trace in §2-§4 found no unsound store or cutoff introduced by the diff.
- **Depth convergence:** on mismatch (ii) at d8, REF, V2 **and** V1 all agree exactly: cp−1130, bestmove d3c4. The divergence is shallow-depth noise that vanishes at the pre-registered target depth.
- **Warm-TT fuzz (48 searches over 6 game sequences):** 2 mismatches, both small (1cp score delta with same bestmove; equal-score bestmove flip) — same noise floor, no compounding drift observed over 8-move sequences.
- Corroboration: the sibling reviews report the same phenomenon for their own diffs (e4b reviewer: one out-of-suite counterexample, scoped; e4c reviewer: 2/72 bestmove flips at d7) — ~2% out-of-suite divergence at d6/d7 is the batch-wide norm for search-ordering changes in this engine, not an E4-a-specific defect.

**Classification: MAJOR-1 (gate-interpretation risk, not a code defect).** The pre-registered guard as written (identity sweep on bench + oracles) passes 27/27 — verified. But the byte-identity property does not extend out-of-suite at shallow depth, so the @200ms pookie gate (movetime, warm TT, 2000 positions) **will** observe score deltas and occasional bestmove flips vs reference at roughly this rate; the gate must be judged on score stability within the A4 band, not bestmove identity (same conclusion the e4b reviewer reached as condition M2). The implementer log discloses this honestly ("identity is empirical, not purely algorithmic", Problems §5).

## 6. krk +4.9% regression (task d): BENIGN

Reproduced exactly (15,438 → 16,199 at every depth; score/bestmove identical: mate3 e2f3). Isolation experiment: the V1 gene (first-move-only, **no** killer full-window gene) regresses krk *more* (16,218, +5.1%) — so the V2 killer gene slightly **helps** krk and is not the cause. The regression is inherent to scout/re-search overhead in a ~15k-node mate tree: few legal moves, near-perfect static ordering, massive transposition density, and early exit at depth 5 (mate found) leave almost no tree for scouting to save, while every scout adds a call frame and occasional re-search. Score identical at all depths ⇒ ordering overhead, not a correctness symptom. Recorded as a per-position caveat; the suite aggregate is −14.4%.

## 7. Merge semantics (task f) — empirically tested in a /tmp clone

- **E4-a × E4-b (history): auto-merges CLEANLY** (tested: `git merge` of the committed e4-b into an e4-a commit → ort strategy, no conflict; merged tree compiles; 144+4 tests pass) — contrary to the implementer log's "textual conflict expected". Semantic check of the merged loop: the history bonus lands inside the beta-cutoff branch, which is reached by full-window cutoffs, scout direct-cutoffs, and re-search cutoffs — each returns immediately after, so the bonus fires **exactly once per returned cutoff** (a scout direct-cutoff is a real cutoff, so the bonus is legitimate); the stopped-scout path returns at :330 before the branch, so aborted searches never update history. No signature conflicts (E4-a touches no signatures; E4-b's `search_with_tt`/`order_moves` param changes merge around the PVS hunk cleanly). **Re-bench the combination still required** (ordering changes shift which moves get full windows under V2's killer gene; e4b×e4c band overlap — killer+history up to 999 vs SEE capture floor 956 — further shifts this in the three-way merge).
- **E4-a × E4-c (SEE): auto-merges cleanly** (tested; 0 build errors) — different regions, as the log predicted.
- **E4-a × E4-d (futility pruning): TEXTUAL CONFLICT confirmed** (tested: `CONFLICT (content)` in `src/search.rs`, confined to the declaration block `first_move` vs `pruned_any`/`fut_*`). The auto-merged body reveals two semantic decisions the merger must make consciously:
  1. **Node-type gating (the pre-registered concern — confirmed as a required merge-time decision).** My trace shows the merged code is TT-store-sound *without* a PV gate (E4-d's `pruned_any` gating composes correctly with PVS store discipline: cutoff Lower stores need no gate since pruned moves can only raise the true value; extra pruning at scout nodes — scout alpha is higher than the full-window alpha would be, so futility fires more easily there — is always covered by the parent's re-search, which re-runs the node at the lower full-window alpha; at null-window parents scout window == full window so behavior equals E4-d standalone). **However**, futility at PV (full-window) nodes injects heuristic error directly into PV/root scores, which breaks E4-a's byte-identity guard in combinations; E4-d's own log declares the node-type gate ("a scout node may prune, a PV node may not") a required merge gate. The merger must choose and document: either gate futility to null-window nodes (preserves PV exactness), or accept score drift in the combination and relax the identity guard to delta bands (e4b reviewer's M2). Either way: re-bench + re-run the oracle sweep for the combination.
  2. **`first_move` consumption ordering:** in the auto-merged body the futility block sits *after* `first_move = false` (:352), so if the first listed move is futility-pruned, the first *searched* move gets scouted instead of the full window. Semantically valid PVS, but it silently changes the gene's meaning; the merger should move the flag consumption after the futility block (first *searched* move gets the full window) or explicitly accept the current semantics. (The futility `continue` correctly lands before `path.push` — no repetition-path leak.)
- **Classification: MAJOR-2 (merge risk).** E4-d combination needs manual conflict resolution plus the two semantic decisions above; E4-b/E4-c combinations are textually clean but semantically interact (full-window gene × ordering bands) and must be re-benched per BASELINE_E4 policy.

---

## 8. Findings summary

| # | severity | finding | evidence |
|---|---|---|---|
| — | BLOCKER | none | — |
| MAJOR-1 | MAJOR | Byte-identity is suite-limited: out-of-suite random middlegames diverge at ~2% at d6 (incl. one 55cp score+bestmove divergence), proven to be the pre-existing ordering-noise floor (reference + benign tie-break perturbation reproduces it exactly, same rate; all engines converge at d8). Not a PVS defect; the @200ms gate must not gate on bestmove identity and must interpret score deltas against this noise floor. | §5; /tmp/e4a-review/fuzz_identity.py, fuzz_refpert.py, fuzz_warmtt.py |
| MAJOR-2 | MAJOR | E4-a×E4-d textual conflict (confirmed empirically) plus two required semantic decisions: node-type gating for futility (PV nodes) and `first_move` consumption ordering; E4-b/E4-c merges are clean but semantically interacting — all combinations re-bench. | §7; /tmp/merge-test |
| MINOR-1 | MINOR | No regression tests pin the PVS invariants (null-window-never-Exact, stopped-scout-never-trusted, re-search condition). Deliberate implementer choice (avoid three-way test-tail conflict with e4b/e4c appends; verified by scratch instrumentation instead) — reasonable, but nothing in-repo catches a future refactor that breaks these invariants. Suggest adding 2–3 tests at merge time (M3). | §3, §4; E4-LOG "No new tests added" |
| MINOR-2 | MINOR | Gains scale with depth: −5.0% @d6, −7.8% @d7 aggregates are below the −10% bar; only d8 meets it. At @200ms the engine reaches roughly d7–d9, so the realized gain may be closer to the d7 number than the d8 headline. krk +4.9% and kiwipete −7.9% per-position caveats (honestly disclosed). | §1 tables |
| MINOR-3 | MINOR | V2 (first+killers full window) deviates from the pre-registered default gene (V1, first-only). Both are inside the pre-registered gene space and both meet the target; V1 remains a verified fallback (source saved, reproduced by me). The merge commit should record which gene was accepted. | §1; E4-LOG genes table |
| NIT-1 | NIT | Implementer log's early arithmetic slip (d8 ref total 20,272,216 vs correct 20,270,216) — self-caught via cross-validation with siblings and disclosed; all final numbers script-computed and reproduced exactly by me. | E4-LOG Problems §2 |
| NIT-2 | NIT | `BASELINE_E4.md` absent from the worktree (branched at ebfe1bd, one commit before the doc-only pre-registration commit) — disclosed; read-only copy used; code bases verified identical by me via the shared base blob (all sibling search.rs diffs index from the same `7a9e2be`). | E4-LOG Problems §1 |
| NIT-3 | NIT | The 16-line PVS comment block is long relative to the 32-line diff; every claim in it checked out under my trace (§2–§4), so it is accurate load-bearing documentation, but it raises the review surface for future edits. | src/search.rs:293-312 |

Not independently verified (flagged, not decided): self-play 8/8 (movetime-based, load-noisy, sanity-only per the log itself); all nps columns (noisy under sibling load).

## 9. Merge-time conditions (M1–M3)

- **M1 (gate criteria):** the pookie @200ms gate judges E4-a on MAE within the Amendment-A4 band (MAE +2%, Spearman −0.01) and score-delta distribution vs reference — **not** bestmove identity; expect ~2% of positions with small deltas at shallow depth (pre-existing noise floor, §5); investigate only >50cp deltas or systematic one-direction bias; any mate-score or oracle regression = reject.
- **M2 (combinations):** E4-d merge requires manual resolution + the node-type gating decision + `first_move` ordering fix (§7); E4-b/E4-c combinations auto-merge but shift the full-window gene's behavior (ordering bands) — re-bench every combination per BASELINE_E4 policy; record the accepted gene (V1/V2) in the merge commit.
- **M3 (test pinning, suggested):** add regression tests at merge time pinning the PVS invariants (e.g. a scout-heavy search stores no Exact entries from null-window nodes; stopped searches match fresh searches at the completed depth — the latter already exists).

## 10. What the pookie @200ms gate must check (priority order)

1. **MAE@200ms on the 2000-position screen vs reference, within the A4 band** — the decisive strength criterion (pre-registered).
2. **Score-delta distribution vs reference at @200ms** against the §5 noise floor (~2% small deltas expected; >50cp or one-direction bias = investigate); bestmove flips at equal/near-equal score are expected noise — do not gate on them.
3. **Depth reached @200ms vs reference** (PVS should reach equal-or-deeper; nps is noisy under load — flag, don't decide).
4. **Mate/oracle positions exact** (mate scores, stalemate, KRK, draw rules) — any miss = reject per pre-registration.
5. **Warm-TT behavior across a game** (TT persists across `go` commands): watch for compounding drift over a sequence, not per-position identity (my 48-search warm-TT fuzz showed only 2 small divergences, no compounding).
6. **Stop-path behavior under real time controls** (movetime/clock searches): stopped scouts must not corrupt results — verified locally (§4) but the gate runs the real deadlines.

---

### Reviewer method note

All worktree access read-only; the only file created in the worktree is this review. Scratch copies used for instrumentation (`/tmp/e4a-instr`, counters on window-width × store-flag × scout outcome), V1 rebuild (`/tmp/e4a-v1`), reference perturbation control (`/tmp/e4a-refpert`), and merge testing (`/tmp/merge-test`, clone of the local repo — the remote gate machine was never touched). Raw fuzz/bench outputs in `/tmp/e4a-review/`.
