# E3-b Review — Aspiration windows (independent reviewer)

- **Target:** E3-b, worktree `/Users/thibaut/ws/morue-e3b` (branch `e3-b`, uncommitted diff vs main `1b7ff65`).
- **Pre-registered bar (BASELINE_E3.md §3):** root node count **−10% or more** at fixed depth with **byte-identical scores** on the bench suite; guards = fixed-depth identity vs main on bench + oracle positions, search-eval MAE @200ms no regression, tests+clippy pass, oracle suite unchanged, eval untouched.
- **Reviewer method:** line-by-line trace of the diff (not the implementer's summary), independent re-run of every quantitative claim, plus adversarial empirical probes (warm-TT sequences, mid-search interrupt, fallback-exercising mate positions, borderline fail-lows). Read-only on source; no commits.
- **Date:** 2026-12-31 (local machine; nothing run on pookie).

---

## Verdict

**SAFE TO MERGE** — from the reviewer side. No BLOCKERs, no MAJORs. The search logic is sound on every edge case traced, all guards verify, and every quantitative claim in E3-LOG.md was independently reproduced exactly (one log arithmetic cell excepted, NIT-1).

**Condition (process, not code):** acceptance rule (e) — the pre-registered **slow-loop gate @200ms** (search-eval MAE no regression + 200ms match gate, two-proportion z-test p>0.05) — is **still unrun** and must pass on pookie before the main agent actually merges. This review covers the contention-immune screening metrics only, per the batch protocol.

**Confidence: high.** Every claim checked was reproduced; the adversarial probes (below) all passed.

**Decisive pookie-side gate should check:** the @200ms movetime gate, because it is the only unrun acceptance criterion and it is exactly where aspiration can fail silently: the fixed-depth node savings (−12.52%) do **not** guarantee a fixed-*time* win — fail-out re-searches spend wall-clock budget, so at 200ms/move the engine may reach shallower depth than main. Concretely: search-eval MAE @200ms vs the new baseline (no regression) and the 40-game book-exit match @200ms vs SF19 1800/2500 (z-test p>0.05 at both levels and pooled), run in the exclusive contention-free window. Secondary (cheap, contention-immune, recommended before merge): a broader fixed-depth identity sweep — e.g. 200 `sample_dev.tsv` positions @ depth 7–8, reference vs e3b binary, scores+bestmoves must match — because identity in this engine is empirical, not algorithmic (MINOR-1).

---

## Findings summary

| Severity | Count | Items |
|---|---|---|
| BLOCKER | 0 | — |
| MAJOR | 0 | — |
| MINOR | 5 | M1 empirical identity residual risk; M2 per-position target misses (aggregate-only); M3 identity-test coverage gaps / overstated log claim; M4 partial d10 spot-check; M5 merge conflict points |
| NIT | 4 | N1 log subtotal arithmetic error; N2 krk double-counted in "9 positions"; N3 fail-low store wipes root best move (ordering only); N4 "root node count" measured as total search nodes |

---

## MINOR findings

### M1 — Byte-identity is empirical, not algorithmic, in this engine (residual risk)
The log's framing "aspiration with proper re-search is exact" is true for *pure* alpha-beta, but morue's interior search is heuristic: null-move pruning (`src/search.rs:395-420`, cutoff decision `score >= beta` depends on the window) and TT-probe cutoffs (`src/search.rs:370-385`) are window-dependent, and the root's narrowed window (`src/search.rs:264` feeds `(-beta, -alpha)` to every child, vs the old `(-INF, -alpha)`) changes interior windows. So a divergent score on some untested position is possible *in principle*, even with perfectly sound bound flags. The pre-registration anticipates exactly this ("identity is the correctness proof" = verify empirically), and the empirical evidence is broad (below), but it is not a proof. **Mitigation present:** re-search-until-exact at the root, sound bounds everywhere, fallback to full window. **Recommendation:** the broader identity sweep listed in the verdict; treat any future score mismatch as a revert trigger.

Evidence gathered (all identical vs reference): official bench @d8, all 7 positions + stalemate oracle (scores *and* bestmoves); in-crate identity test 8 FENs × depths 1–5 (passes); warm-TT 3-`go` sequence with a mid-search interrupt (3/3 completed searches identical); mate positions that force the full-window fallback (KRK cp514→mate3 jump at d5).

### M2 — Target met on aggregate only; 4 of 9 positions individually miss −10%
Independently reproduced per-position deltas @d8: startpos −15.09%, bookexit2 −20.65%, tactical −40.83% clear the bar; **kiwipete −8.44%, bookexit1 −4.18%, pawn_endgame −3.19% miss it; krk/oracle_krk +0.68% regress** (mate-score re-search, +105 nodes). The pre-registered text ("root node count −10% or more … on the bench suite") reads naturally as a suite aggregate — the same shape as E3-a's "−15% on the bench suite" — and on that reading the target is **met** (−12.52% 9-position, −12.53% bench-only). The implementer flagged the per-position spread honestly (E3-LOG §7). If the main agent reads the target as per-position, this is a partial miss and the KEEP call needs an explicit judgment; I read it as aggregate and do not renegotiate the bar.

### M3 — Identity test coverage gaps; log overstates its TT-flag power
`test_search_aspiration_identity` (src/main.rs:1716-1760) compares cold-TT `search()` vs cold-TT `search_full_window()` at depths 1–5 with **no time limit and no stop flag**. It would catch: an accepted bound reported as exact (direct score mismatch) and interior (negamax) bound-flag bugs (score divergence via cutoffs). It would **not reliably catch**: (a) a wrong flag on the *root* entry specifically — `root()` never probes TT bounds, only `tt_best` for ordering (src/search.rs:253), so root flags are consumed only via rare transpositions of the root key into the tree; (b) warm-TT cross-`go` poisoning (real UCI usage persists the TT, src/uci.rs:72-75); (c) stop-path bugs. The log's claim that the test "catches … wrong TT bound flags" (E3-LOG §4) is therefore overstated for root entries. **Mitigation:** I covered (b) and (c) empirically with a UCI-level warm-TT + mid-search-interrupt probe (identical results, below); (a) is low-impact because root stores are sound by construction (trace below) and root flags are barely read.

### M4 — Depth-10 spot-check is partial
E3-LOG §3's d10 check covers 6 of 9 positions; **kiwipete, bookexit1, bookexit2 (the three largest searches) are missing**. My d8 run covers all positions, so the gap is small, but the d10 evidence should not be cited as suite-wide.

### M5 — Merge conflict points (concrete, from reading e3a/e3c diffs)
- **e3b × e3c — direct conflict on the search entry point.** e3c renames `search_with_tt` → `search_with_state` and adds a `corrhist` parameter; e3b keeps `search_with_tt` and rewrites its body to delegate to `search_impl(..., aspiration: bool)` plus a `#[cfg(test)] search_full_window` (src/search.rs:104-127). Same function, both rewritten → manual merge required (e3c's own log flags this too). Both also insert const blocks **immediately after `FIFTY_MOVE_LIMIT`** (e3b: `ASPIRATION_*` at src/search.rs:64-66; e3c: the whole `CORRHIST_*` block at the same anchor) → text conflict. Both edit around the `Searcher` struct literal in the entry function.
- **e3b × e3a — const-block adjacency + same-anchor test append.** e3a inserts `LMR_*` between `NULL_PATH_MARKER` and the `FIFTY_MOVE_LIMIT` comment; e3b inserts after `FIFTY_MOVE_LIMIT` — overlapping diff context, probable text conflict. Function bodies are distinct (e3a edits the `negamax()` move loop; e3b rewrites `root()` and inserts `root_aspiration()` immediately before `negamax()`), but the insertion points are adjacent. **Both append tests at src/main.rs:1713 with identical context** (after the same pre-existing test, before `// ---- UCI ----`) → direct text conflict when combining.
- **Semantic (no line conflict, but re-verification required):** e3c perturbs static evals inside search, so byte-identity vs reference is void by design (e3c changed the pre-existing fingerprint test 50→51 at src/main.rs:1606; e3b correctly leaves it untouched). Any e3b+e3c combination needs re-baselining, and e3b's identity test reference would need updating. e3a+e3b: LMR activates at interior depth ≥ 5 (root depth ≥ 6) while e3b's identity test caps at depth 5 — the combined test would **not** exercise the LMR×aspiration interaction; combination experiments at depth ≥ 6 need fresh identity verification.
- All three experiments append tests to src/main.rs → append-order conflicts expected; combination merges are manual per the batch protocol.

---

## NIT findings

- **N1 — Log arithmetic error (E3-LOG §2 V1 table).** The bench-only subtotal cell reads `17745672 / −12.45%`; the sum of the log's own per-position rows is **17,729,672 / −12.53%** (I reproduced every per-position number exactly via the official bench command — the measurements are honest, only the subtotal cell is mis-added, off by exactly 16,000). The headline 9-position figure (−12.52%, 20,288,222 → 17,747,783) is correct. Fix the cell when appending results to EXPERIMENTS.md; conclusion unchanged.
- **N2 — "9 positions" double-counts krk.** The bench `krk` FEN and `oracle_krk` FEN are identical (`1R6/8/8/8/8/7k/4K3/8 w - - 0 1`), so the 9-position aggregate counts krk's 15,438 nodes twice. Immaterial (0.08% of total nodes) but sloppy.
- **N3 — Fail-low store evicts the root best move (ordering only).** `src/search.rs:293` stores `Upper(alpha_orig)` with `best: None`; depth-preferred replacement (src/tt.rs:69-73) lets it replace the previous iteration's Exact entry, so the next iteration's `tt_best` probe returns None and ordering falls back to `preferred` alone. No correctness impact (ordering heuristic only); worth knowing when interpreting per-iteration node counts.
- **N4 — "Root node count" is measured as total search nodes.** The pre-registered metric says "root node count"; what was measured (and what I re-measured) is the engine's total node counter (all iterations, including quiescence; `root()` itself never calls `enter_node`). Both binaries use the same counter, so the comparison is valid; noting the interpretation only. Style note (not a finding): the `aspiration: bool` parameter threading (src/search.rs:129-165) is slightly un-idiomatic but simple, explicit, and in repo style.

---

## Correctness trace (adversarial, line-by-line)

All line numbers refer to the modified `src/search.rs` in the worktree.

1. **`root()` window semantics and TT store flags — sound.** Fail-high: first move with `score >= beta` stores `Lower(beta, Some(m))` and returns `(m, beta)` early (lines 264-269). Fail-low: no move raised alpha above `alpha_orig` → stores `Upper(alpha_orig, None)` (lines 290-294). Exact: stored only when `alpha > alpha_orig` (lines 281-288). Bound directions verified: a child fail-high yields a root searched score that is an *upper* bound on that move's true score, so fail-low ⟹ true score ≤ alpha_orig (Upper sound); a child fail-low yields a root score ≥ beta that is a *lower* bound (Lower sound); any score that raises alpha came from a child return strictly inside its window, hence exact (Exact sound). **A failed aspiration search cannot poison the TT with a wrong Exact flag** — the classic bug the pre-registration warns about is structurally absent. Interior `negamax()` store logic is unchanged and was already window-sound.
2. **Full-window path is byte-identical to the old `root()`.** With `beta = INF` the child window is `(-INF, -alpha)`, exactly the old call (line 258); the beta cutoff cannot fire (no score reaches INF = 1e9; |scores| ≤ MATE_SCORE + ply ≈ 1e6); the Exact-store condition `alpha > alpha_orig = -INF` always holds after ≥1 move (every real score > −INF), reproducing the old unconditional Exact store. First iteration takes this path (`best == None`, line 161-164), as does the test reference (`aspiration == false`).
3. **`root_aspiration()` widening and termination — sound.** Window only grows: fail-low sets `alpha = score − delta ≤ old alpha` (line 332), fail-high sets `beta = score + delta > old beta` (line 334, score == beta fail-hard); delta grows geometrically 25→50→100→200 (line 336); at `attempt > 3` (line 320) the window is forced to `(-INF, INF)`. The full-window search **provably always returns exact** (fail-low impossible: the first move always raises alpha above −INF; fail-high impossible: no score ≥ INF), so the loop terminates — max 5 root searches per iteration (1 initial + 3 widened + 1 full-window), matching the log's description. No off-by-one: the true score is never excluded because the window monotonically grows and the fallback is exact. The `?` on line 324 propagates `None` (stop / terminal) out of the loop correctly.
4. **Mate scores near window edges — sound.** `saturating_sub/add` with `.max(-INF)/.min(INF)` clamps (lines 314-315, 332-334) prevent overflow; `prev_score` is bounded by MATE_SCORE ≪ INF anyway. `beta` can exceed MATE_SCORE (e.g. prev = 999997 → beta = 1000022): harmless — fail-high simply cannot fire above MATE_SCORE, so the window behaves as a wider one; symmetric for alpha < −MATE_SCORE. TT mate normalization is consistent: root stores with `ply = 0` (lines 267, 287, 293) and `store_score`/`probe_score` (src/tt.rs:96-113) were verified sound for root entries probed via transposition at other plies. The mate early-exit in `search_impl` consumes only *accepted exact* scores, so it behaves identically to full-window. Empirically: KRK d5 returns mate3/e2f3 on both binaries.
5. **Time-interrupt during a re-search — clean.** `root()` returns `None` when `self.stopped` (line 261) before any store on that path; `root_aspiration` propagates it via `?` (line 324); `search_impl` breaks and keeps the last **completed** depth's move/score (lines 166-173). No garbage is returned or stored after stop is noticed; interior stores that happened before the stop was noticed are sound bounds. **Empirical probe:** identical command stream to both binaries — startpos d7, kiwipete d6, tactical d8 **interrupted after 1s by a new `position`** (worker stopped, result discarded per src/uci.rs:163-177), then bookexit2 d6 on the warm TT. Result: all three completed searches byte-identical in score+bestmove between reference and e3b (cp35/e2e4, cp70/e2a6, cp−15/b1c3), no panic, no stale bestmove from the aborted search.
6. **First-iteration and disabled paths** — covered in (2); `max_depth == 0` and terminal-position fallbacks unchanged.
7. **Untouched interplay** — negamax, quiescence, null-move, draw detection (repetition/50-move/insufficient material), MAX_PLY clamping, killer logic, and depth arithmetic (`root` only called with depth ≥ 1, so `depth - 1` cannot underflow) are all outside the diff; the root's path push/pop around child calls is unchanged, so repetition detection sees the same path structure.
8. **The full-window fallback is genuinely exercised by the in-crate test.** Measured reference score progression on the identity test's KRK FEN: d1–d4 = cp516/516/518/514, d5 = mate3 — a ~999,481 cp jump. Within `search(depth = 5)`, iteration 5 opens with window ≈ [489, 539] and suffers **4 consecutive fail-highs** (widenings of 25/50/100/200 cp cannot cover a ~1M cp jump) before the `attempt > 3` fallback fires — and the test passes, so the fallback returns the exact mate score and best move. The second mate FEN (`k7/8/8/2K5/8/8/8/7R`) exercises the same path at depth 3 (cp495 → mate2). Multi-widening (2nd/3rd widening) is exercised by the same positions.
9. **Borderline fail-lows occur in real bench runs and are handled.** Reference progressions show swings of exactly ±25 cp (kiwipete d6→d7: 70→45; bookexit1 d5→d6: 60→35, d7→d8: 45→20) — the true score landing exactly on the window edge, i.e. `score <= alpha` fail-lows that trigger the widening path (line 331-332). Identity held on all of these positions at d8 (my bench run).

---

## Test coverage assessment

- **New tests are meaningful.** `test_search_aspiration_identity` (src/main.rs:1716-1760) is a real differential test against an in-crate full-window reference across 8 FENs (quiet middlegames, kiwipete, tactical, stalemate oracle, two mate positions, pawn endgame, hanging queen) × depths 1–5, asserting best move, score, **and completed depth** — the depth assertion also pins the mate early-exit interplay. As proven in trace (8), it exercises fail-high widening, multi-widening, and the full-window fallback. `test_search_aspiration_reduces_nodes` (src/main.rs:1762-1790) pins the aggregate node reduction at d6 over 5 positions with an honestly documented one-sided inequality (single positions may regress).
- **Coverage gaps** = M3 (cold TT only, depths ≤ 5, no stop/time-limit; root-entry flags not reliably covered).
- **Pre-existing oracle tests untouched and passing.** `git diff src/main.rs` is **pure additions (0 deletions)** — no pre-existing test modified, so nothing is masked. Mate-in-1/2, deep mate, stalemate-at-horizon, draw detection, fifty-move, the full perft suite, and TT mate-score normalization all exist and pass. `cargo test --release`: **141 passed + 4 (tests/uci_cli.rs) = 145, 0 failed, 6 ignored** — the 6 ignored are pre-existing deep perft tests (`#[ignore = "slow in debug mode"]`, src/main.rs:2442+), outside the diff. Matches the log exactly.
- **Clippy:** fresh `cargo clippy --release --all-targets` (after `touch` to defeat cache): clean, 0 warnings. Repo lint conventions (clippy.toml: unwrap/expect/panic allowed in tests only) respected — grep confirms no unwrap/expect/panic in non-test code; new tests use `.unwrap()` on `Board::from_fen`, consistent with pre-existing tests and allowed in tests.

## Guard compliance

- **`src/eval.rs` untouched** — verified: `git diff --stat` shows only `src/search.rs` (+137/−9) and `src/main.rs` (+76/−0); `src/eval.rs`, `src/tt.rs`, `src/uci.rs`, `src/board/`, `tests/` all have empty diffs. Static eval behavior identical by construction.
- Repo philosophy: comments explain WHY (extensive, in repo style), small focused functions (`root_aspiration` is a clean separate function), no bitboards, no new dependencies, offset-based board untouched, numeric literals need no underscores (25/2/3), tests live in src/main.rs. `search_full_window` being `#[cfg(test)]` in the non-test file is documented and acceptable.

## Independent metric verification (everything re-run by me, local machine)

Official pre-registered command, both binaries, depth 8, cold TT per position (`ucinewgame` between):

| position | ref nodes | e3b nodes | Δ | score | bestmove |
|---|---|---|---|---|---|
| startpos | 954590 | 810515 | −15.09% | cp0 = cp0 | e2e4 = e2e4 |
| kiwipete | 5344247 | 4893400 | −8.44% | cp25 = | d5e6 = |
| bookexit1 | 9050605 | 8671894 | −4.18% | cp20 = | d4b3 = |
| bookexit2 | 2149114 | 1705250 | −20.65% | cp−10 = | b1c3 = |
| krk | 15438 | 15543 | +0.68% | mate3 = | e2f3 = |
| pawn_endgame | 5950 | 5760 | −3.19% | cp95 = | e2e3 = |
| tactical | 2750272 | 1627310 | −40.83% | cp5 = | b1c3 = |
| oracle_stalemate (direct UCI) | 2568 | 2568 | 0.00% | cp0 = | e6f7 = |
| **bench-only (7)** | **20270216** | **17729672** | **−12.53%** | 0 mismatches | |
| **9-position** | **20288222** | **17747783** | **−12.52%** | 0 mismatches | |

Every per-position number matches E3-LOG's V1 table exactly; scores and bestmoves byte-identical everywhere. Aggregates recomputed by me (see N1 for the log's mis-added bench-only cell). Target **−10% met on aggregate** with identity holding. Additional probes: warm-TT + interrupt sequence (trace 5) identical; reference control run in `/tmp/e3b_control.txt` confirms the reference binary equals unmodified main node-for-node on all 9 positions (valid baseline); V1≡V3 raw files support the "widening factor not binding on this suite" claim (only wall-times differ). Not re-verified: the d10 spot-check (partial anyway, M4) and the greedy self-play (sanity only, run under load by the implementer — appropriately labeled).

**Measurement weaknesses noted:** (a) headline numbers came from the implementer's scratch harness `/tmp/e3b_compare.py`, not the stock bench — but I reproduced them with the stock bench exactly, so provenance is now independently confirmed; (b) the stock bench's 60s/position timeout fired under load for the implementer (bookexit1) — my sequential runs completed within timeout, but under heavier load the official command is fragile at d8; (c) movetime-based gates unrun (process, see verdict); (d) fixed-depth node counts are deterministic and contention-immune, so load does not corrupt them — only wall-clock timeouts.

---

## Residual risks & recommendations for the main agent

1. **Run acceptance rule (e) on pookie before merging** — the @200ms search-eval MAE guard and the 200ms match gate. This is the decisive check (see verdict); fixed-depth node savings do not imply fixed-time strength.
2. **Optional, cheap, contention-immune:** broaden the fixed-depth identity sweep (e.g. 200 sample_dev positions @ d7–8, ref vs e3b) to shrink the empirical-identity residual risk (M1) before merge.
3. Fix the log's bench-only subtotal cell (N1) when appending to EXPERIMENTS.md; note the krk double-count (N2) if the 9-position aggregate is cited.
4. If the target is read per-position rather than aggregate (M2), record that judgment explicitly in EXPERIMENTS.md.
5. Combination merges (e3a/e3c) are manual and need fresh identity verification — concrete conflict points in M5; in particular e3b+e3c voids byte-identity vs reference by design, and e3a+e3b is untested at depth ≥ 6.

---

## Confidence

**High.** The diff is small (2 files, +213/−9) and was traced line-by-line; every quantitative claim in the implementer's log was independently reproduced with the pre-registered tooling; the classic aspiration failure modes (TT poisoned with wrong Exact flags, un-re-searched fail-outs, window excluding the true score, mate-edge overflow, stop-path corruption, non-terminating widening) were each either proven absent by code trace or falsified empirically with targeted probes (warm TT, mid-search interrupt, fallback-forcing mate jumps, borderline fail-lows). The only residual risk is the inherent empirical nature of identity under heuristic pruning (M1), which the pre-registration explicitly delegates to exactly the checks that were run — plus the still-pending @200ms gate, which is a process condition, not a property of this diff.
