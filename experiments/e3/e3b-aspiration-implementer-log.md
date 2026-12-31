# E3-b — Aspiration windows: experiment log

- **Hypothesis:** E3-b (pre-registered in `BASELINE_E3.md`, fixed): search the
  root of each iterative-deepening iteration with a narrow window around the
  previous iteration's score instead of the full `(-INF, +INF)`; widen on fail
  low/high; fall back to the full window after N re-searches. Exact if every
  fail-out is re-searched.
- **Pre-registered target:** root node count **−10% or more** at fixed depth
  with **byte-identical scores** vs the reference binary on the whole bench
  suite + oracle positions (startpos, kiwipete, stalemate
  `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1`, KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`).
- **Guards:** (a) score/bestmove identity vs reference is decisive; (b) cargo
  test + clippy clean; (c) `src/eval.rs` untouched; (d) sanity self-play vs
  greedy; TT must not be poisoned by failed aspiration searches.
- **Worktree:** `/Users/thibaut/ws/morue-e3b` (branch `e3-b`, base `1b7ff65`).
  Diff left uncommitted. Reference binary:
  `/Users/thibaut/ws/morue-main-ref/moruesec` (unmodified main).
- **Result: target MET — KEEP recommended.** Final genes: initial delta 25 cp,
  widening ×2, max 3 re-searches before full-window fallback. Aggregate node
  count **−12.52%** at depth 8 over bench+oracle (−12.45% bench-only), with
  **byte-identical scores and best moves on all 9 positions** (0 mismatches),
  also identical at depth 10 spot-check. Details below.

## 1. Design chosen and why

Aspiration windows at the **root only** (the pre-registered scope), inside the
iterative-deepening loop in `src/search.rs`:

- **First iteration** (no previous score): full window `(-INF, INF)` —
  unchanged.
- **Later iterations:** `root_aspiration()` searches with
  `prev_score ± ASPIRATION_DELTA`. On a fail-out it widens the **failing side
  past the observed bound** (`alpha = score − delta` on fail-low,
  `beta = score + delta` on fail-high) and re-searches; `delta` grows by
  `ASPIRATION_WIDEN_FACTOR` each fail-out. After `ASPIRATION_MAX_RESEARCHES`
  widened re-searches it falls back to the **full window**, which is always
  exact. The window only ever grows, so the true score is never excluded.
- **Only exact results are accepted** (score strictly inside the window), so
  the returned score/best move are identical to a full-window search.

Correctness-critical points (the "classic bugs" the pre-registration warns
about), all handled in `root()`:

1. **Fail-low at the root is re-searched, never accepted.** `root()` reports a
   score `<= alpha_orig` as an upper bound; `root_aspiration()` widens and
   re-searches. The best move from a failed search is discarded.
2. **Wrong bound flags never stored.** `root()` stores `Exact` only when a move
   raised alpha above the original window (`alpha > alpha_orig`); a fail-low
   stores `Upper(alpha_orig)`, a fail-high (beta cutoff) stores
   `Lower(beta)`. A failed aspiration search therefore cannot poison the TT
   with an exact flag on a bound. (Interior-node store logic in `negamax()` was
   already window-sound and is unchanged.)
3. **Window always widened enough:** the failing side jumps past the observed
   bound and the delta grows geometrically; the full-window fallback bounds the
   cost and guarantees termination/exactness.

Why root-only: it is the pre-registered scope, it keeps the change small and
reviewable, and the root window is what narrows every root move's search
window `(alpha, beta)` → child window `(-beta, -alpha)`, which is where the
pruning savings come from.

Implementation shape (repo conventions kept: small focused functions,
comments explain why, no bitboards, no new deps):

- `root()` gained `(alpha, beta)` parameters, a beta cutoff at the root, and
  window-aware TT stores (above). In the full-window case its behavior is
  byte-identical to the old `root()` (the beta cutoff never fires at
  `beta = INF`; the store is always `Exact`).
- New `root_aspiration()` implements the widen/fallback loop.
- `search_with_tt()` now delegates to `search_impl(..., aspiration: bool)`; a
  `#[cfg(test)] search_full_window()` runs the same loop with aspiration
  disabled — the in-crate reference the identity test checks against.
- Genes as constants: `ASPIRATION_DELTA`, `ASPIRATION_WIDEN_FACTOR`,
  `ASPIRATION_MAX_RESEARCHES`.
- `src/eval.rs` **not touched** (static eval is a guard metric).

## 2. Gene variants tried (all measurements)

Method: fixed-depth comparison vs the reference binary, cold TT per position
(`ucinewgame` between positions), deterministic. Harness: a scratch script
`/tmp/e3b_compare.py` driving both binaries over UCI (reuses
`tools/search_eval.py`'s `UciEngine`), printing score/bestmove/nodes side by
side and flagging mismatches. Equivalent to the required bench command:

```
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth 8
```

(runs for both binaries; the scratch harness additionally covers the two
oracle FENs and does the side-by-side diff). Reference baseline was confirmed
by a **control run**: the unmodified worktree binary is byte-identical to the
reference on all 9 positions including node counts (`/tmp/e3b_control.txt`).

Reference baseline @ depth 8 (score / bestmove / nodes):

| position | score | bestmove | nodes |
|---|---|---|---|
| startpos | cp0 | e2e4 | 954590 |
| kiwipete | cp25 | d5e6 | 5344247 |
| bookexit1 | cp20 | d4b3 | 9050605 |
| bookexit2 | cp-10 | b1c3 | 2149114 |
| krk | mate3 (depth 5) | e2f3 | 15438 |
| pawn_endgame | cp95 | e2e3 | 5950 |
| tactical | cp5 | b1c3 | 2750272 |
| oracle_stalemate | cp0 | e6f7 | 2568 |
| oracle_krk | mate3 (depth 5) | e2f3 | 15438 |
| **TOTAL (9)** | | | **20288222** |
| TOTAL bench-only (7) | | | 20270216 |

### V1 — delta 25, widening ×2, max 3 re-searches (FINAL) — `/tmp/e3b_v1.txt`

| position | ref nodes | V1 nodes | Δ nodes | score | bestmove |
|---|---|---|---|---|---|
| startpos | 954590 | 810515 | −15.09% | cp0 = cp0 | e2e4 = e2e4 |
| kiwipete | 5344247 | 4893400 | −8.44% | cp25 = | d5e6 = |
| bookexit1 | 9050605 | 8671894 | −4.18% | cp20 = | d4b3 = |
| bookexit2 | 2149114 | 1705250 | −20.65% | cp-10 = | b1c3 = |
| krk | 15438 | 15543 | +0.68% | mate3 = | e2f3 = |
| pawn_endgame | 5950 | 5760 | −3.19% | cp95 = | e2e3 = |
| tactical | 2750272 | 1627310 | −40.83% | cp5 = | b1c3 = |
| oracle_stalemate | 2568 | 2568 | +0.00% | cp0 = | e6f7 = |
| oracle_krk | 15438 | 15543 | +0.68% | mate3 = | e2f3 = |
| **TOTAL (9)** | 20288222 | 17747783 | **−12.52%** | **0 mismatches** | |
| TOTAL bench-only (7) | 20270216 | 17745672 | **−12.45%** | | |

**Target met** (−12.52% ≥ −10%, byte-identical scores).

### V2 — delta 40, widening ×2, max 3 — `/tmp/e3b_v2.txt`

| position | V2 nodes | Δ nodes | score/bestmove |
|---|---|---|---|
| startpos | 815541 | −14.57% | identical |
| kiwipete | 4778021 | −10.60% | identical |
| bookexit1 | 8419183 | −6.98% | identical |
| bookexit2 | 1758427 | −18.18% | identical |
| krk | 15543 | +0.68% | identical |
| pawn_endgame | 5866 | −1.41% | identical |
| tactical | 2361375 | −14.14% | identical |
| oracle_stalemate | 2568 | +0.00% | identical |
| oracle_krk | 15543 | +0.68% | identical |
| **TOTAL (9)** | 18172067 | **−10.43%** | 0 mismatches |

Wider initial window → fewer fail-outs but less pruning per successful search.
**Worse than V1 overall** (notably tactical −14.1% vs −40.8%). Rejected.

### V3 — delta 25, widening ×4, max 3 — `/tmp/e3b_v3.txt`

Node counts **byte-identical to V1** on every position (TOTAL 17747783,
−12.52%, 0 mismatches). Interpretation: no iteration ever needed a *second*
widening — fail-outs are rare at these depths and a single widening (same in
V1 and V3) always sufficed, so the widening factor never came into play. The
×2 vs ×4 gene is **not binding** here; V1's ×2 kept (pre-registered primary
value, simpler).

### Gene conclusion

Delta 25 cp is better than 40 cp; widening ×2 vs ×4 is indistinguishable on
this suite (fail-outs rare). **Final: delta 25, ×2, max 3 re-searches.**
Stability-scaled delta (smaller window when recent iterations agree) was
considered but not implemented: the target is already met, fail-outs are rare
(so the delta is rarely binding), and it would add state/complexity against
the repo's simplicity convention.

## 3. Fixed-depth before/after (scores + nodes)

See the V1 table in §2 (reference = "before", V1 = "after"). Scores and best
moves are **byte-identical** on every position; only node counts change. Extra
confidence at **depth 10** (`/tmp/e3b_v1_d10.txt`, 6 faster positions): all
identical, aggregate −21.77% —

| position | ref nodes | V1 nodes | Δ | score/bestmove |
|---|---|---|---|---|
| startpos | 10697287 | 10228234 | −4.38% | cp15 / e2e4 identical |
| tactical | 25198935 | 17844223 | −29.19% | cp0 / b1c3 identical |
| pawn_endgame | 11238 | 10984 | −2.26% | cp115 / e2e3 identical |
| oracle_stalemate | 5019 | 5019 | +0.00% | cp0 / e6f7 identical |
| krk / oracle_krk | 15438 | 15543 | +0.68% | mate3 / e2f3 identical |

Direct UCI spot-checks (pattern: `printf 'uci\nisready\nposition fen <FEN>\ngo
depth 6\n'; sleep; printf 'quit\n'` | binary | grep): tactical depth 6 → ref
`cp5 b1c3 195752` vs V1 `cp5 b1c3 162860`; stalemate depth 6 → both `cp0 e6f7
974`; KRK depth 6 → both `mate3 e2f3` (ref 15438, V1 15543 nodes). All
identical scores/best moves.

## 4. Tests and clippy

- `cargo test --release` (in worktree): **141 passed + 4 (tests/uci_cli.rs) =
  145, 0 failed**, 6 ignored (pre-existing). Includes two new tests in
  `src/main.rs`:
  - `test_search_aspiration_identity`: 8 FENs (startpos, kiwipete, tactical,
    stalemate oracle, KRK, pawn endgame, hanging queen, mate-in-two) × depths
    1..=5 — `search()` (aspiration) vs `search_full_window()` must match on
    best move, score, and completed depth. This is the in-crate correctness
    proof (catches un-re-searched fail-lows and wrong TT bound flags).
  - `test_search_aspiration_reduces_nodes`: aggregate nodes over 5 positions
    at depth 6, aspiration < full-window (measured 1354915 vs 1474270, −8.1%;
    single positions can regress, e.g. startpos 71754 vs 63444, when fail-outs
    cost more than the narrow window saves — the aggregate is what matters).
- `cargo clippy --release --all-targets`: **clean** (0 warnings/errors; no
  unwrap/expect/panic/unreachable in non-test code, literals use underscore
  separators).

## 5. Sanity self-play vs greedy

```
~/.local/bin/uv run --with python-chess tools/match.py --engine ./target/release/moruesec --opponent greedy --games 8
```

**8W 0D 0L = 100%** (all checkmate; 4 as White, 4 as Black). Does not lose to
the greedy material-grabber. Guard (d) satisfied. (Run on the shared local
machine under load from the other E3 agents; this is a sanity guard, not a
rating measurement.)

## 6. Problems encountered

- **Shared-machine contention:** the local machine runs the other E3 subagents
  concurrently (load ~8–12). Fixed-depth node counts are deterministic and
  contention-immune, but wall-clock timeouts in `tools/search_eval.py bench`
  (hardcoded 60 s) can fire under load — one early parallel bench run timed
  out on bookexit1. Mitigation: ran benches sequentially with a scratch
  harness using a 280 s timeout; all reported numbers are deterministic
  fixed-depth counts, unaffected by load.
- **Aspiration can regress single positions** (startpos +13% nodes at depth 6,
  bookexit1 +1.2%) when fail-outs cost more than the narrow window saves; the
  aggregate across the suite is strongly negative (−12.52% at depth 8). Noted
  honestly; the pre-registered target is on the suite aggregate.
- **KRK/oracle_krk slightly more nodes** (+0.68%): mate scores make the
  iteration scores jump, so a fail-out re-search occurs; tiny absolute cost
  (105 nodes).
- No correctness problems: identity held on every position at every depth
  tested (1–5 in tests, 6 spot-checks, 8 and 10 full/partial suite) — no
  fail-low/fail-high or TT-poisoning bug materialized.

## 7. KEEP/REVERT recommendation vs the pre-registered target

**KEEP.** Against the fixed acceptance rule:

- (a) **Identity decisive:** byte-identical scores and best moves vs the
  reference on all 9 bench+oracle positions at depth 8 (0 mismatches), and on
  the depth-10 spot-check; in-crate identity test passes at depths 1–5 on 8
  positions. No Wrong-implementation signal.
- (b) cargo test 145/145 pass, clippy clean.
- (c) `src/eval.rs` untouched (static eval guard intact).
- (d) **Target metric:** aggregate root node count **−12.52%** at depth 8
  (bench-only −12.45%), exceeding the pre-registered **−10%** with identical
  scores. **Interpretation note (honest):** the −10% is met on the **suite
  aggregate**, which is how "node count −10% on the bench suite" is read here
  (same reading as E3-a's "−15% on the bench suite"). It is **not** met on
  every individual position: tactical −40.8%, bookexit2 −20.7%, startpos
  −15.1% clear it, but kiwipete −8.4%, bookexit1 −4.2%, pawn_endgame −3.2%
  fall short and krk/oracle_krk are +0.7% (mate-score re-search). If the main
  agent reads the target as per-position, this is a partial miss and the KEEP
  call should weigh that.
- (e) Sanity self-play vs greedy: 8/8 wins.
- TT interplay verified: failed aspiration searches store only sound bounds
  (Upper on fail-low, Lower on fail-high, Exact only when exact); identity
  across all positions confirms no poisoning.

Caveats for the main agent: (i) the slow-loop gate (search-eval MAE @200 ms,
200 ms match gate) is **not** run here — movetime measurements need the
exclusive window on the measurement machine, per the batch protocol; this log
covers the contention-immune fixed-depth screening metrics only. (ii) Under a
movetime limit, aspiration re-searches spend part of the budget, so the
strength effect at fixed time (vs fixed depth) is exactly what the @200 ms
gate should measure. (iii) Single positions can regress in nodes (startpos at
shallow depth); the win is an aggregate effect.

## 8. Cross-reading (other E3 logs)

- **`morue-e3c/E3-LOG.md` exists** (correction histories) and was read.
  Relevant to e3b:
  - **Entry-point conflict (flagged by e3c too):** e3c renames
    `search_with_tt` → `search_with_state` and adds a `corrhist` parameter;
    e3b keeps `search_with_tt` and adds `search_impl(..., aspiration: bool)`
    plus a `#[cfg(test)] search_full_window()`. Combining e3b+e3c needs a
    manual merge of the search entry point.
  - **`Searcher` struct:** e3c adds a field; e3b adds none but rewrites
    `root()` and adds `root_aspiration()`. Distinct methods, same impl block.
  - **Const block adjacency:** e3c inserts its `CORRHIST_*` consts around
    `NULL_PATH_MARKER`/`FIFTY_MOVE_LIMIT`; e3b inserts `ASPIRATION_*` right
    after `FIFTY_MOVE_LIMIT`. Adjacent region — expect a small manual merge.
  - **Fingerprint test divergence (by design):** e3c changed
    `test_search_iterative_deepening`'s hardcoded depth-3 startpos score
    50 → 51 (corrhist perturbs scores). e3b leaves it at 50 — aspiration is
    exact and preserves the fingerprint. If both merge, e3c's score change
    governs that test; no line-level conflict (e3b doesn't touch that test).
  - e3c confirms the **stock `bench` 60 s/position timeout** on bookexit1 at
    depth 8 (same problem e3b hit) and likewise used only depth-based,
    contention-immune metrics locally. e3c's self-play also swept greedy 8–0
    under load.
  - e3c's corrhist updates live in the **`negamax()` move loop** (beta
    cutoffs) — a loop e3b does **not** touch, so e3b is orthogonal to it.
- **`morue-e3a/E3-LOG.md` does not exist yet** (e3a still running). Read
  e3a's uncommitted diff **read-only** instead: e3a (LMR) touches only
  `src/search.rs` (+46) and `src/main.rs` (+82); it adds `LMR_*` consts after
  `NULL_MOVE_REDUCTION` and edits the **`negamax()` move loop**. e3b does not
  modify `negamax()`, so the e3a/e3b function bodies are distinct; the shared
  regions are the top-of-file const block (adjacent insertions) and the
  `impl Searcher` area (e3b's `root_aspiration()` is inserted just before
  `negamax()`, where e3a edits) — minor adjacency, no same-line conflict
  expected. e3a+e3c both edit the `negamax()` move loop (e3c flagged that
  pair); e3b is not part of that conflict.
- **All three** append tests to `src/main.rs` → append-order conflicts only.
  None of e3a/e3b touches `src/eval.rs`; e3c touches `src/board/` and
  `src/uci.rs` (unique to it).

---

### Appendix: exact commands

```
# build (worktree)
cargo build --release            # binary at target/release/moruesec

# tests + lint
cargo test --release
cargo clippy --release --all-targets

# required bench (both binaries), depth 8
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine /Users/thibaut/ws/morue-main-ref/moruesec --depth 8
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine ./target/release/moruesec --depth 8

# side-by-side bench+oracle diff (scratch harness, cold TT per position)
~/.local/bin/uv run --with python-chess /tmp/e3b_compare.py /Users/thibaut/ws/morue-main-ref/moruesec ./target/release/moruesec --depth 8 --timeout 280

# UCI spot-check pattern
{ printf 'uci\nisready\nposition fen <FEN>\ngo depth 6\n'; sleep 5; printf 'quit\n'; } | <binary> | grep -E '^info depth|bestmove'

# sanity self-play
~/.local/bin/uv run --with python-chess tools/match.py --engine ./target/release/moruesec --opponent greedy --games 8
```

Raw outputs: `/tmp/e3b_control.txt` (unmodified vs reference), `/tmp/e3b_v1.txt`,
`/tmp/e3b_v2.txt`, `/tmp/e3b_v3.txt`, `/tmp/e3b_v1_d10.txt`, `/tmp/e3b_final.txt`
(final-binary confirmation).
