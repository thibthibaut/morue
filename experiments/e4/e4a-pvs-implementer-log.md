# E4-a LOG — PVS (principal variation search)

- Worktree: `/Users/thibaut/ws/morue-e4a` (branch `e4-a`), base main @ ebfe1bd
- Date: 2026-12-31. Implementer: E4-a subagent. Status: **uncommitted diff, not pushed** (per rules).
- Pre-registration: `BASELINE_E4.md` §E4-a (read-only copy at `/Users/thibaut/ws/morue/BASELINE_E4.md`;
  **the file was NOT present in this worktree** — only `BASELINE_E3.md` was. Nothing outside this
  worktree was modified. Same situation as siblings e4b/e4c reported.)
- **Target (pre-registered, fixed):** fixed-depth bench nodes **−10% or more @d8** with
  **byte-identical scores+bestmoves** vs reference (identity sweep d6/d7/d8 on the bench suite +
  stalemate FEN `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` + KRK FEN `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`).
- **Guards:** oracle suite unchanged; `src/eval.rs` untouched; a stopped scout search must never
  contribute a score or TT store; TT bound flags after scout fail-high/re-search correct (a scout
  fail-high stores a Lower bound, not Exact); root unchanged (pre-registered default).

## Result summary (TL;DR)

**KEEP — target met by both measured gene variants; V2 left in the worktree.**

- Bench total nodes @d8: **20,270,216 → 17,349,242 = −14.4%** (V2, recommended) and
  **→ 17,505,318 = −13.6%** (V1, pre-registered default). Target −10% met by both.
  @d7: −7.8% (V2) / −7.3% (V1). @d6: −5.0% (V2) / −4.8% (V1) — PVS scales with depth as the
  TT warms the move ordering (classic PVS behavior).
- **Byte-identical scores+bestmoves vs reference in all 27 identity cells** (7 bench positions ×
  d6/d7/d8 = 21, plus stalemate FEN × 3 depths, plus KRK FEN × 3 depths) — for **both** V1 and V2.
  Zero score deltas, zero bestmove changes. Identity is empirical here (TT interactions), not just
  algorithmic — see Problems.
- Oracle suite: **139 passed / 0 failed** (+4/4 UCI integration tests) unchanged and green for
  baseline, V1 and V2; clippy `--release --all-targets` clean; `src/eval.rs` untouched
  (`git diff --stat`: `src/search.rs` only, +32/−1).
- Self-play vs greedy: **V1 8W 0D 0L**, **V2 8W 0D 0L** (all wins by checkmate, no errors).
- Pre-registered stop/TT guards verified by proof + scratch-copy instrumentation:
  null-window (scout) nodes stored **0** Exact entries across the whole oracle suite and the d8
  bench searches; stopped scouts fired 8 times in time-limited tests with all stop-consistency
  tests green.

## Design and why

Alpha-beta re-searches every non-cutoff move with the full window `(-beta, -alpha)`. When the move
ordering is good, the first move is best and every later move only needs to be *refuted* — a null
(scout) window `(alpha, alpha+1)` proves "this move cannot raise alpha" far cheaper than a full
window. PVS = search move 1 full-window, scout the rest, re-search full-window only on scout
fail-high. Exactness-preserving with a correct re-search; pairs with E3-b aspiration (both touch
windows — merge order matters, combinations re-benched per BASELINE_E4).

Implementation (all in `src/search.rs`, `negamax` move loop only; **root unchanged** per the
pre-registered default; quiescence unchanged; null-move pruning unchanged):

- **Full-window moves (gene):** V1 = first move only. V2 (recommended) = first move **and killer
  moves** (the TT move is already first via `prioritize`, so "first+TT+killers" = first+killers
  here). Rationale measured below: killers are likely-best quiets; giving them the full window
  avoids scout fail-high re-searches on them.
- **Scout:** `-negamax(child, depth-1, ply+1, -alpha-1, -alpha, true)` for every other move.
- **Re-search condition:** `!self.stopped && scout > alpha && scout < beta` → re-search with the
  full window `(-beta, -alpha)`. The `scout < beta` half is load-bearing: a scout score `>= beta`
  is already a cutoff (and at a null-window node `beta == alpha+1` *any* fail-high is a cutoff), so
  it is used directly — instrumentation shows this avoids ~95% of would-be re-searches
  (startpos d8: 2,363 scout fail-highs → only 120 re-searches).
- **Stop paths (pre-registered guard):** a stopped scout returns a meaningless score; the
  re-search condition requires `!self.stopped`, and the existing post-call `if self.stopped {
  return 0; }` (after `path.pop()`) runs before the score can raise alpha, update killers, or
  reach the TT. A stopped re-search is caught by the same check. Structurally, a node that notices
  the stop returns before *any* store, so a partial (stopped) search can never store a bound.
- **TT flags (pre-registered guard):** scout = null-window node. In a null-window node any alpha
  raise implies `score >= beta` (integer scores, `beta == alpha+1`), which takes the early
  fail-high return that stores **Lower** — so the end-of-loop **Exact** store is unreachable from a
  null-window node (fail-low stores Upper). Verified empirically below (0 occurrences).
- No PV-node flag added (morue has none): at null-window nodes PVS degenerates to plain alpha-beta
  anyway (scout window == full window), so a flag would only matter at full-window nodes, which
  V1/V2 already handle uniformly. Documented per the pre-registration note; deferred as a
  structural change beyond this experiment.

## Genes and variants measured

| gene | V1 (pre-registered default) | V2 (**recommended, in worktree**) |
|---|---|---|
| non-root moves getting the full window | first only | first + killers (TT move is first via `prioritize`) |
| re-search window | full `(-beta, -alpha)` | full `(-beta, -alpha)` (unchanged) |
| re-search condition | `alpha < scout < beta` | same |
| scout node types | all negamax nodes (root excluded) | same |
| root | unchanged | unchanged |

Gene values considered but **not** tried (rationale, honest negative space):

- **Re-search window widened by a margin:** any re-search window narrower than full can return a
  bound where the parent then raises alpha / stores Exact — it directly threatens the
  byte-identity guard this hypothesis's correctness rests on, and the target was already met
  without it. Not worth the identity risk.
- **PV-node flag / scout only at non-PV-expected nodes:** requires adding a PV flag (structural
  change); at null-window nodes scouting is a no-op anyway, so the gene only redistributes
  full-window vs scout at full-window nodes, which V2's killer gene already tunes. Deferred.

## Verification

### Reference validity

`/Users/thibaut/ws/morue-main-ref/moruesec` (main @139e4c9; worktree is main @ebfe1bd, src
identical). Spot-check: unmodified worktree build vs reference on kiwipete d6 (sleep pattern) →
byte-identical (`info depth 6 score cp 70 nodes 780305`, `bestmove e2a6`). Full-suite reference
column cross-validated against siblings e4b's and e4c's independently measured reference columns —
**exact match per position at d6/d7/d8** (totals d6 1,492,019 / d7 5,574,761 / d8 20,270,216).

### Tests and clippy (final code = V2)

- `cargo test --release`: **139 passed, 0 failed, 6 ignored** + **4/4** in `tests/uci_cli.rs`.
  Same for the unmodified baseline and for V1 (each variant built and tested before measuring).
  Includes all pre-existing mate-in-N, stalemate, quiescence, draw, TT and perft oracles.
- `cargo clippy --release --all-targets`: **clean** (0 warnings) for baseline, V1, V2, final.
- `src/eval.rs` untouched. No new tests added to `src/main.rs` — deliberate: (a) the
  pre-registered correctness proof is the external identity sweep (27 cells byte-identical), which
  is stronger than any in-test pin; (b) the existing stop-consistency tests
  (`test_search_time_stop_keeps_last_completed_depth`, `test_search_stop_flag`) pass under PVS and
  exercise stopped scouts; (c) siblings e4b (+5 tests) and e4c (+9 tests) both append to
  `mod tests` in `src/main.rs` — a third append would create a three-way tail conflict at merge.
  Guard behavior was verified by scratch-copy instrumentation instead (below).

### Fixed-depth bench vs reference (the decision metric)

Command (from the worktree; `uv` per repo rules; `bench` sends `ucinewgame` per position, so TT
starts empty per position; each position is one `go depth N` with iterative deepening 1..N inside):

    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth {6,7,8}

Node counts are deterministic and contention-immune (verified: independent re-runs reproduce every
count exactly — V1 original run == V1 re-bench from saved source; V2 first run == V2 re-run ==
final-binary re-run, all 21 cells). **nps columns recorded but flagged NOISY** (siblings building
concurrently) and not used for any decision. Totals computed by script (`e4a-raw/compare.py`).

**d6** (reference total 1,492,019) — score/bestmove identical to reference in every cell, both variants:

| position | ref | V1 | Δ | V2 | Δ |
|---|---|---|---|---|---|
| startpos | 63,444 | 66,212 | +4.4% | 63,247 | −0.3% |
| kiwipete | 780,305 | 779,289 | −0.1% | 779,438 | −0.1% |
| bookexit1 | 224,920 | 235,819 | +4.8% | 228,921 | +1.8% |
| bookexit2 | 209,849 | 169,584 | −19.2% | 173,023 | −17.5% |
| krk (d5, mate) | 15,438 | 16,218 | +5.1% | 16,199 | +4.9% |
| pawn_endgame | 2,311 | 2,250 | −2.6% | 2,213 | −4.2% |
| tactical | 195,752 | 151,251 | −22.7% | 153,857 | −21.4% |
| **TOTAL** | **1,492,019** | **1,420,623** | **−4.8%** | **1,416,898** | **−5.0%** |

**d7** (reference total 5,574,761):

| position | ref | V1 | Δ | V2 | Δ |
|---|---|---|---|---|---|
| startpos | 600,631 | 489,690 | −18.5% | 476,475 | −20.7% |
| kiwipete | 2,478,141 | 2,481,836 | +0.1% | 2,478,014 | −0.0% |
| bookexit1 | 909,389 | 921,112 | +1.3% | 901,884 | −0.8% |
| bookexit2 | 717,059 | 627,766 | −12.5% | 612,717 | −14.6% |
| krk | 15,438 | 16,218 | +5.1% | 16,199 | +4.9% |
| pawn_endgame | 4,176 | 3,895 | −6.7% | 3,849 | −7.8% |
| tactical | 849,927 | 629,526 | −25.9% | 652,549 | −23.2% |
| **TOTAL** | **5,574,761** | **5,170,043** | **−7.3%** | **5,141,687** | **−7.8%** |

**d8** (reference total 20,270,216) — the pre-registered target depth:

| position | ref | V1 | Δ | V2 | Δ |
|---|---|---|---|---|---|
| startpos | 954,590 | 750,452 | −21.4% | 737,280 | −22.8% |
| kiwipete | 5,344,247 | 4,922,749 | −7.9% | 4,919,861 | −7.9% |
| bookexit1 | 9,050,605 | 8,005,126 | −11.6% | 7,842,889 | −13.3% |
| bookexit2 | 2,149,114 | 1,656,738 | −22.9% | 1,641,981 | −23.6% |
| krk | 15,438 | 16,218 | **+5.1%** | 16,199 | **+4.9%** |
| pawn_endgame | 5,950 | 5,382 | −9.5% | 5,336 | −10.3% |
| tactical | 2,750,272 | 2,148,653 | −21.9% | 2,185,696 | −20.5% |
| **TOTAL** | **20,270,216** | **17,505,318** | **−13.6%** | **17,349,242** | **−14.4%** |

Scores/bestmoves (identical for ref, V1, V2 at every depth — zero deltas, no flags needed):
d8 = cp0 e2e4 / cp25 d5e6 / cp20 d4b3 / cp-10 b1c3 / mate3 e2f3 / cp95 e2e3 / cp5 b1c3;
d7 = cp35 e2e4 / cp45 d5e6 / cp45 d4b3 / cp-5 b1c3 / mate3 / cp95 / cp10 b1c3;
d6 = cp0 b1c3 / cp70 e2a6 / cp35 d4b3 / cp-15 b1c3 / mate3 / cp95 / cp5 b1c3.

Target reading, stated honestly (aggregate reading per the E3-b A2 precedent): the suite **total**
@d8 is −14.4% (V2) / −13.6% (V1) — target met by both. Per position @d8, V2 ranges −22.8%..+4.9%:
kiwipete (−7.9%), pawn_endgame (−10.3%, V1 −9.5%) and **krk (+4.9%, V1 +5.1%)** are individually
at or below the −10% bar; krk is a ~15k-node mate tree where scout/re-search overhead outweighs
the savings (score/bestmove identical). d6/d7 aggregates are below −10% — PVS pays re-search
overhead at shallow depths where the TT-cold ordering is weak, and pays off as depth (and TT
warmth) grows. V2 ≥ V1 on the aggregate at every depth (deterministic), and V2 fixes V1's d6
regressions on startpos/bookexit1; V1 is slightly better on tactical @d7/d8.

### Identity sweep (pre-registered extra FENs, direct UCI sleep pattern)

    { printf 'uci\nisready\nposition fen <FEN>\ngo depth <D>\n'; sleep 20; printf 'quit\n'; } \
      | <binary> | grep -E '^info depth|^bestmove'

Stalemate FEN `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` — ref vs V1 vs V2, all depths **cp 0, bestmove
e6f7** (byte-identical); nodes d6/d7/d8: ref 974/1,662/2,568 → V1 945/1,611/2,487 → V2
945/1,611/2,487. KRK FEN `1R6/8/8/8/8/7k/4K3/8 w - - 0 1` — all depths stop at depth 5 (mate
found): ref/V1/V2 all **mate 3, bestmove e2f3** (byte-identical); nodes ref 15,438 → V1 16,218 →
V2 16,199. Raw: `e4a-raw/sweep-{ref,v1,v2}.txt`.

### Stop-path and TT-flag guards (scratch-copy instrumentation)

Instrumented a **scratch copy** (`/tmp/e4a/instr`, never the worktree) of the V2 code with
counters; instrumented builds reproduce the exact V2 node counts (no perturbation). Results
(`e4a-raw/guard-instrumentation*.txt`):

- **Scout/re-search activity (path is live, not vacuous):** kiwipete d6: 84,253 scouts → 425
  fail-highs → 46 re-searches; startpos d8: 284,986 scouts → 2,363 fail-highs → 120 re-searches;
  tactical d8: 643,524 scouts → 4,573 fail-highs → 129 re-searches; stalemate d8: 1,225 scouts →
  19 fail-highs → 2 re-searches. Identity holds with re-searches firing.
- **TT-flag guard:** Exact stores from a node whose window was null at loop start: **0** across
  the whole oracle suite (115 search calls) and all four big d8 bench searches — scout nodes never
  store Exact (they store Lower on fail-high, Upper on fail-low), matching the proof above.
- **Tight-window Exact stores:** 4 in the suite, all with entry window `(-INF, beta)` where alpha
  rose to `beta−1` *during* the loop (logged: `loop=(-1000000000,515) now=(514,515)` etc.).
  Analyzed sound: only full-window or re-searched (exact) scores can raise alpha — a scout score
  used directly either fails to raise alpha or is already a cutoff — so the stored Exact is the
  exact max. 0 occurrences in the d8 bench searches.
- **Stopped scouts:** 8 across the suite (time-limited tests) — the stop genuinely fires inside
  scouts; all stop-consistency tests green (`test_search_time_stop_keeps_last_completed_depth`
  compares a stopped search against a fresh search at the completed depth: identical move+score).

### Self-play sanity

    ~/.local/bin/uv run --with python-chess tools/match.py --engine target/release/moruesec \
        --opponent greedy --games 8

V1 → 8W 0D 0L 0E (all checkmates, 10–48 plies); V2 → 8W 0D 0L 0E (all checkmates, 13–57 plies).
No losses, no errors, no illegal moves (python-chess referee). movetime-based (100ms), so treated
as a sanity check only, not a strength metric; heavy stop-path exercise.

## Problems and notes

1. **`BASELINE_E4.md` missing from the worktree** (only `BASELINE_E3.md`). Read read-only from
   `/Users/thibaut/ws/morue/BASELINE_E4.md`; the E4-a section matched the task prompt exactly.
   Nothing outside this worktree was modified.
2. **Arithmetic slip caught by cross-validation:** an early private note mis-added the d8
   reference total (20,272,216 vs correct 20,270,216). All totals in this log are script-computed
   from per-position counts and match e4b's and e4c's independent reference columns exactly.
3. **File-management slip, recovered rigorously:** the V1 bench output file was overwritten during
   variant switching; V1 numbers were re-derived by rebuilding from the saved V1 source
   (`e4a-raw/search-v1.rs.txt`) and re-benching — the re-bench reproduced the original V1 counts
   exactly (itself a determinism check). Every number in this log comes from a file in
   `e4a-raw/`, not from memory.
4. **Ad-hoc FEN typo caught by cross-checking:** one instrumentation spot-check used a mistyped
   bookexit1 FEN (dropped the b8 knight) and produced wildly different nodes/score; caught because
   it didn't match the bench table, re-run with the correct FEN → matched exactly. Cross-checking
   ad-hoc UCI runs against the bench table is worthwhile.
5. **Identity is empirical, not purely algorithmic:** PVS changes which nodes are visited, hence
   TT contents, hence later cutoffs. Byte-identity held on all 27 cells here, but that is a
   measurement on this suite, not a theorem about all positions; the @200ms pookie gate and any
   broader sweep remain the strength/correctness backstop. No identity failure was observed at any
   depth, so no bug-vs-TT-ordering investigation was needed.
6. **krk regresses +4.9..+5.1% at every depth** for both variants (tiny mate tree; overhead >
   savings; score/bestmove identical). kiwipete @d8 is −7.9% (below the per-position bar).
   Recorded as caveats per the aggregate reading.
7. **Gene sweeping stopped at two variants** (default + one): the default met the target, and the
   two untried genes are documented with rationale above rather than measured.
8. nps numbers in all raw logs are **noisy** (concurrent sibling builds) and were not used.

## Cross-reading / merge-conflict points

Sibling logs read at cross-reading time: `/Users/thibaut/ws/morue-e4b/E4-LOG.md` (history,
KEEP V1, −42.9% @d8) and `/Users/thibaut/ws/morue-e4c/E4-LOG.md` (SEE, KEEP V2, −54.4% @d8).

- **e4b (history) × e4a (me): textual conflict expected in `negamax`.** e4b adds a `history`
  param to the `order_moves` call just above my rewritten loop and a `self.history.bonus(...)`
  line in the beta-cutoff branch inside it. Semantic notes for the merger: a scout fail-high
  reaches the same cutoff branch, so the history bonus fires exactly once per returned cutoff;
  my stopped-scout path returns before the cutoff branch, so aborted searches never update
  history (correct). PVS benefits from better ordering (fewer scout fail-highs → less re-search
  overhead), so the combination should compose well — **re-bench required**. e4b adds a
  `history: &mut History` param to `search_with_tt` (call site `uci.rs::spawn_search`); my diff
  changes no signatures → no conflict there. e4b appends 5 tests to `mod tests`; I add none → no
  tail conflict from my side.
- **e4c (SEE) × e4a (me): different regions of `src/search.rs`** (e4c: `move_score` capture band +
  quiescence `!in_check` pruning; me: the `negamax` move loop) — hunks should auto-merge (e4c's
  cross-reading concurs). Semantic: SEE capture ordering changes which move is first (gets the
  full window); e4c's quiescence pruning shrinks the trees PVS scouts; e4c V2 already carries
  ≤5cp score deltas (pruning is heuristic), so the combination's correctness bar is the oracle
  suite + score-delta guards, **not** byte-identity vs reference. Re-bench required.
- **e4b × e4c band overlap (flagged in e4c's log):** e4b killers score 500+own history (up to
  999), overlapping e4c's capture band floor (956..999). With my V2 gene (killers get the full
  window), *which* moves get full windows shifts in the three-way combination — re-bench.
- **Reference cross-validation:** my reference bench column matches e4b's and e4c's independently
  measured columns per-position exactly at d6/d7/d8.
- Merge-order note (from BASELINE_E4): E4-a pairs with E3-b aspiration (both touch windows);
  combinations are re-benched at merge time per policy.

## Recommendation

**KEEP — V2 left in the worktree** (`src/search.rs` +32/−1, uncommitted; raw data in `e4a-raw/`,
also uncommitted):

- Pre-registered target **met**: −14.4% bench nodes @d8 (suite total; V1 default: −13.6%, also
  met), −7.8% @d7, −5.0% @d6.
- **Byte-identical scores+bestmoves vs reference in all 27 identity cells** (21 bench + stalemate
  ×3 + KRK ×3), for both variants — the pre-registered correctness proof.
- All guards green: oracle suite unchanged (139+4, baseline/V1/V2 alike), clippy clean, eval.rs
  untouched, stopped-scout and TT-flag guards verified by proof + instrumentation (0 bad Exact
  stores from null-window nodes; stopped scouts never contribute), self-play 8/8 for both variants.
- V2 chosen over V1 because it is better on the pre-registered metric at every depth
  (deterministic measurements) and fixes V1's shallow-depth regressions on startpos/bookexit1,
  at the cost of a small per-move killer scan; **V1 remains a fully-verified fallback** (source
  saved at `e4a-raw/search-v1.rs.txt`; flipping back is a one-hunk change) if the reviewer
  prefers the pre-registered default gene or dislikes the killer scan.
- Residual risks for the pookie @200ms gate: gains scale with depth (d6 only −5.0%); krk
  per-position regression (+4.9%); identity is empirical on this suite; combinations with e4b/e4c
  (and E3-b) must be re-benched.

## Reproduction

    cd /Users/thibaut/ws/morue-e4a
    cargo test --release                       # 139 passed + 4 integration
    cargo clippy --release --all-targets       # clean
    cargo build --release
    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench \
        --engine target/release/moruesec --depth 8
    ~/.local/bin/uv run --with python-chess tools/match.py \
        --engine target/release/moruesec --opponent greedy --games 8

Raw outputs (uncommitted, in-worktree): `e4a-raw/` — `ref-bench-d678.txt`, `v1-bench-d678.txt`,
`v2-bench-d678.txt`, `v2-final-bench-d678.txt` (final binary re-run, identical), `sweep-{ref,v1,v2}.txt`,
`selfplay-{v1,v2}.txt`, `baseline-tests.txt`, `guard-instrumentation*.txt`, `compare.py`
(table generator), `search-v1.rs.txt` (V1 source for the fallback flip).

Git diff (uncommitted, in-worktree only): `src/search.rs` (+32/−1). `src/eval.rs` untouched.
