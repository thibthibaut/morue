# E3-a — LMR (late move reductions): experiment log

- **Hypothesis (pre-registered in `BASELINE_E3.md` §E3-a, fixed):** moves late
  in the ordering are searched at reduced depth; a fail-high on the reduced
  search triggers a full-depth re-search. Morue today searches every move at
  full depth with a full window.
- **Pre-registered target:** fixed-depth bench node count **−15% or more** vs
  the reference binary. Guards: (a) `cargo test --release` all pass incl.
  mate-in-N/stalemate oracles; (b) clippy clean; (c) `src/eval.rs` untouched;
  (d) fixed-depth tactical scores not systematically degraded (flag any delta
  > 100 cp); (e) sanity self-play vs greedy.
- **Worktree:** `/Users/thibaut/ws/morue-e3a` (branch `e3-a`, base `1b7ff65`).
  Diff left **uncommitted**, nothing pushed. Reference binary:
  `/Users/thibaut/ws/morue-main-ref/moruesec` (unmodified main). Local machine
  only throughout.
- **Result: target MET — KEEP recommended** (with caveats in §10). Final
  genes: `R=1`, late threshold `index >= 4`, `LMR_MIN_DEPTH=5`, exemptions =
  TT move / killers / captures / promotions / gives-check / in-check,
  re-search trigger = fail-high (`score >= beta`). Aggregate bench nodes at
  depth 8: **20,270,216 → 9,311,991 = −54.1%**; max per-position score delta
  **+20 cp** (flag threshold 100 cp); KRK row byte-identical to reference.

## 1. Design chosen and why

LMR lives **only in the `negamax()` move loop** of `src/search.rs` (the root
always searches every move at full depth — pre-registered scope). For each
move, in order:

```rust
let reduce = depth >= LMR_MIN_DEPTH          // 5
    && index >= LMR_LATE_INDEX               // 4
    && !in_check                             // node not in check
    && !board.is_capture(&m)                 // not a capture
    && m.promotion().is_none()               // not a promotion
    && Some(m) != tt_best                    // not the TT move
    && !self.killers[ply_index].contains(&Some(m))  // not a killer
    && !is_in_check(&child);                 // does not give check
```

A reduced move is searched at `depth - 1 - LMR_REDUCTION` (R=1) with the same
window; if that search fails high (`score >= beta`) it is re-searched at full
depth before the score is used. The gives-check test is placed last in the
condition because it is the expensive one (attack detection on the child) and
only matters when all cheaper exemptions passed.

**Why `LMR_MIN_DEPTH = 5` (the gene that mattered most):** reductions only
happen at interior depth ≥ 5, so iterative-deepening iterations up to depth 5
are *identical* to a search without LMR (root iteration D reaches interior
depth D−1; LMR activates from D ≥ 6). This keeps the shallow mate/stalemate
oracles exact — measured: both KRK mate-in-3 positions at depth 5 return the
same score, best move **and node count** as the reference binary (15,438 /
9,503 nodes). Lower values were measured to miss a mate-in-3 at depth 5
(§2, V1–V3). The reduced search also stays well above quiescence (reduced
depth ≥ 3), so a reduction never drops a move straight into the capture-only
horizon.

Genes as constants at the top of `src/search.rs` (inserted after
`NULL_PATH_MARKER`, before `FIFTY_MOVE_LIMIT`): `LMR_MIN_DEPTH`,
`LMR_REDUCTION`, `LMR_LATE_INDEX`. `src/eval.rs` **not touched**; no changes
outside `src/search.rs` + tests in `src/main.rs`.

## 2. Gene variants tried (all measurements)

Method: fixed-depth UCI probes, cold TT per probe (fresh process or
`ucinewgame`), deterministic node counts. Spot pattern (task-prescribed):

```
{ printf 'uci\nisready\nposition fen <FEN>\ngo depth <D>\n'; sleep <s>; printf 'quit\n'; } | <binary> | grep -E '^info depth|bestmove'
```

Reference spot values (unmodified main): krk1 `1R6/8/8/8/8/7k/4K3/8 w - - 0 1`
d5 → `mate3, 15438 nodes, e2f3` (stops at depth 5); krk2
`k7/8/8/1K6/8/8/8/1R6 w - - 0 1` d5 → `mate3, 9503, b5b6`; mate-in-2
`k7/8/8/2K5/8/8/8/7R w - - 0 1` d4 → `depth 3, mate2, 1128, c5b6`; stalemate
`7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` d2 → `cp0, 38, e6f7`; startpos d6 →
`cp0, 63444, b1c3`; tactical d6 → `cp5, 195752, b1c3`; kiwipete d6 → `cp70,
780305, e2a6`; bookexit1 d6 → `cp35, 224920, d4b3`; pawn_end d6 → `cp95,
2311, e2e3`.

| probe | ref | V1 (R1, late≥4, MD3, fail-high) | V2 (V1 + re-search on alpha-raise) | V3 (R1, late≥6, MD3, fail-high) | **V4 (R1, late≥4, MD5, fail-high) — FINAL** |
|---|---|---|---|---|---|
| krk1 d5 | mate3 / 15438 / e2f3 | **cp518 / 8907 / e2f2 — MATE MISSED** | cp518 / 8020 / b8b7 — missed | cp518 / 9081 / b8b7 — missed | **mate3 / 15438 / e2f3 — identical** |
| krk1 d6 | mate3 (at d5) | mate3 at d6 / 22018 (1 iter late) | mate3 at d6 / 20928 | mate3 at d6 / 22716 | mate3 (at d5) / 15438 — identical |
| krk2 d5 | mate3 / 9503 / b5b6 | **cp502 / 5305 / b5c6 — MISSED** | cp502 / 5305 / b5c6 — missed | mate3 / 5912 / b5b6 — fixed | **mate3 / 9503 / b5b6 — identical** |
| mate2 d4 | mate2 / 1128 / c5b6 | identical | identical | identical | identical |
| stalemate d2 | cp0 / 38 / e6f7 | identical | identical | identical | identical |
| startpos d6 | cp0 / 63444 / b1c3 | cp40 / 39380 / d2d4 (−37.9%) | cp0 / 52209 / b1c3 (−17.7%) | cp40 / 39664 / d2d4 | **cp0 / 55515 / b1c3 (−12.5%, identical score+move)** |
| tactical d6 | cp5 / 195752 / b1c3 | cp5 / 91347 / b1c3 (−53.3%) | cp5 / 81131 / b1c3 (−58.6%) | cp5 / 102130 / b1c3 (−47.8%) | **cp5 / 129966 / b1c3 (−33.6%, identical)** |
| kiwipete d6 | cp70 / 780305 / e2a6 | cp70 / 483194 / e2a6 (−38.1%) | n/a (probe timed out under load) | cp70 / 483330 / e2a6 (−38.1%) | **cp70 / 775675 / e2a6 (−0.6%, identical)** |
| bookexit1 d6 | cp35 / 224920 / d4b3 | cp50 / 103761 / d4b3 (−53.9%) | cp60 / 89963 / d4b3 (−60.0%) | cp40 / 149203 / d4b3 (−33.7%) | **cp40 / 179688 / d4b3 (−20.1%, +5cp)** |
| pawn_end d6 | cp95 / 2311 / e2e3 | cp95 / 1777 (−23.1%) | cp95 / 1778 | cp95 / 2275 | **cp95 / 2235 (−3.3%, identical)** |
| cargo test | 139+4 pass | 139+4 pass* | — | — | **142+4 pass (3 new tests)** |

\* V1 passed the cargo suite only because `test_search_deep_mate` (max_depth 6)
still found the mate one iteration later (d6); the depth-5 probe above shows
the mate-in-3 was missed at its first-visible depth — treated as an
oracle-style failure per guard (a) ("adjust exemptions … until oracles
pass") and the variant was rejected.

**Reading of the sweep:**
- **V1** (the pre-registered starting point: R=1, late≥4, min depth 3,
  fail-high re-search): biggest node savings, but misses the KRK mate-in-3 at
  depth 5 on both oracle positions (returns cp518/cp502, wrong move). The miss
  mechanism: on PV nodes the window is full (`beta = INF`), so a fail-high
  re-search never fires and a reduced search that hides the mate keeps its
  low score.
- **V2** (re-search whenever the reduced score raises alpha, which subsumes
  fail-high since `alpha < beta`): fixes startpos (cp0/b1c3, identical to
  ref) but does **not** fix the KRK d5 misses — a reduced search that neither
  sees the mate nor beats the running alpha is still kept.
- **V3** (late threshold ≥ 6): fixes krk2 but not krk1 — the krk1 miss comes
  from reducing the *attacker's* (K+R, many moves) moves, not the defender's,
  so the threshold is not the lever.
- **V4** (min depth 5 — "don't reduce at low remaining depth", the adjustment
  the guards suggest): all shallow oracles exact by construction (iterations
  ≤ 5 untouched), still −12%…−34% nodes on the d6 probes and −54.1% aggregate
  at d8 (§3). **Chosen.**

Not tried (target already met decisively; more aggression would only add
tactical-blindness risk): R=2 / depth-scaled R=2 at depth ≥ 8 (note: at bench
depth 8 the deepest interior node has depth 7, so an R=2-at-depth≥8 gene never
fires in this bench — it would only matter for deeper real-game searches).

## 3. Fixed-depth before/after — bench suite @ depth 8 (required command)

```
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine /Users/thibaut/ws/morue-main-ref/moruesec --depth 8   # EXIT=0
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine ./target/release/moruesec --depth 8                    # EXIT=0
```

| position | ref nodes | V4 nodes | Δ nodes | ref score | V4 score | Δ cp | ref move | V4 move |
|---|---|---|---|---|---|---|---|---|
| startpos | 954,590 | 782,879 | −17.99% | cp0 | cp20 | +20 | e2e4 | d2d4 |
| kiwipete | 5,344,247 | 4,920,197 | −7.94% | cp25 | cp25 | 0 | d5e6 | d5e6 |
| bookexit1 | 9,050,605 | 1,309,606 | −85.53% | cp20 | cp40 | +20 | d4b3 | d4b3 |
| bookexit2 | 2,149,114 | 1,014,388 | −52.80% | cp−10 | cp−10 | 0 | b1c3 | b1c3 |
| krk | 15,438 (depth 5) | 15,438 (depth 5) | 0.00% | mate3 | mate3 | 0 | e2f3 | e2f3 |
| pawn_endgame | 5,950 | 5,432 | −8.71% | cp95 | cp95 | 0 | e2e3 | e2e3 |
| tactical | 2,750,272 | 1,264,051 | −54.04% | cp5 | cp5 | 0 | b1c3 | b1c3 |
| **TOTAL** | **20,270,216** | **9,311,991** | **−54.06%** | | | **max +20** | 6/7 identical | |

- **Target −15% met by a wide margin** (−54.1% aggregate; every position ≤
  reference, range −7.9%…−85.5%, krk identical).
- **Guard (d):** no per-position score delta exceeds +20 cp (flag threshold
  100 cp); 5/7 scores identical, 6/7 best moves identical; the two +20 cp
  deltas (startpos, bookexit1) are scattered, not systematic (no position
  degraded by >20 cp; none negative beyond noise). LMR is score-inexact by
  nature — the task brief explicitly does not expect byte-identical scores
  here (unlike E3-b aspiration).
- **Determinism verified:** direct re-runs reproduce the bench exactly —
  ref bookexit1 d8 = 9,050,605 nodes / cp20 / d4b3 and V4 bookexit1 d8 =
  1,309,606 / cp40 / d4b3 (the −85.5% is real, confirmed twice); ref startpos
  d8 = 954,590 / cp0 / e2e4. Post-final-rebuild spot checks are byte-identical
  to pre-rebuild (comment-only edit).
- Cross-validation: the e3b and e3c logs report **identical reference numbers**
  for all 7 bench positions (e.g. bookexit1 9,050,605; tactical 2,750,272;
  startpos d6 63,444) — three independent runs agree.

Direct UCI spot-check (task pattern, tactical FEN, depth 6):

```
REF: info depth 6 score cp 5 nodes 195752 / bestmove b1c3
V4:  info depth 6 score cp 5 nodes 129966 / bestmove b1c3
```

## 4. Tests and clippy

- `cargo test --release` (in worktree): **142 passed + 4 (tests/uci_cli.rs),
  0 failed**, 6 ignored (pre-existing). Baseline was 139+4; **3 new tests
  added, no pre-existing test modified** (all mate/stalemate/perft oracles
  pass unmodified):
  - `test_search_lmr_reduces_nodes` — startpos d6: score 0, best move b1c3
    (both identical to reference), nodes < 60,000 (measured 55,515 with LMR
    vs 63,444 without; bound sits between so disabling LMR fails).
  - `test_search_lmr_keeps_shallow_mates_exact` — both KRK mate-in-3 FENs at
    depth 5: exact `MATE_SCORE−5`, depth 5, reference best moves (e2f3/b5b6)
    and **exact reference node counts** (15,438 / 9,503) — pins the
    "iterations ≤ 5 identical to no-LMR" invariant; reducing at lower
    remaining depth (V1–V3) fails this test.
  - `test_search_lmr_tactical_score_sane` — tactical FEN d6: score 5, best
    move b1c3 (reference values), nodes < 150,000 (measured 129,966 vs
    195,752 without LMR).
- `cargo clippy --release --all-targets`: **clean** (0 warnings; no
  unwrap/expect/panic/unreachable in non-test code; literals use underscore
  separators).
- `git diff --stat src/eval.rs` is empty — static-eval guard intact (guard c).

## 5. Sanity self-play vs greedy (guard e)

```
~/.local/bin/uv run --with python-chess tools/match.py --engine ./target/release/moruesec --opponent greedy --games 8
engine vs greedy over 8 games (movetime 100ms): 8W 0D 0L 0E — 100% (all checkmate, 25–52 plies; 4 as White, 4 as Black)
```

Does not lose to the greedy material-grabber. (Run on the shared local machine
under load from the sibling E3 agents; sanity guard, not a rating measurement.)

## 6. Extra due diligence — deep-mate discovery at depths ≥ 6 (honest flag)

LMR is active in iterations ≥ 6, so mates *first visible* at depth ≥ 6 can be
affected. Probed with 30 random KRK positions (python-chess generated), both
binaries at depths 6/7/8, cold TT per search:

- 21/90 probes differ, almost all ±2–6 cp or best-move-only differences with
  equal scores — expected LMR approximation noise, no systematic direction.
- **2/30 positions show a mate-class disagreement at d8** (flagged per guard
  (d)'s >100 cp rule, though these are extra-suite positions, not bench):
  - `k7/8/8/8/1K6/8/8/3R4 w - - 0 1`: ref d8 `mate6`; V4 d8 `cp510`, d9
    `mate6`. Independent boolean mate solver (python-chess): **true DTM = 9
    plies (mate in 5), first visible at depth 9** — i.e. the *reference's own*
    d8 "mate 6" claim is already approximate (pre-existing null-move/TT bound
    propagation; ref claims mates before the true first-visible depth with
    inexact distance labels), and V4's d9 claim lands exactly at the true
    first-visible depth.
  - `8/8/8/8/5R2/8/7k/3K4 w - - 0 1`: ref d8 `mate8` (and stops; same nodes
    d8–d12); V4 d8 `cp520`, d9 `mate7`. True DTM = 11 plies (first visible at
    d11) — both engines claim early via bounds; V4's label (ply 13) is closer
    to the truth than ref's (ply 15).
- Net: on deep KRK mates V4's discovery is delayed by ~1 iteration relative
  to the reference, on top of the reference's own approximate fixed-depth mate
  claims. The pre-registered oracle suite (exact mate scores at pinned depths
  ≤ 6) is unaffected because iterations ≤ 5 are identical to the reference.
  In real games iterative deepening continues past the first-visible depth, so
  the mate is found one iteration later; the @200 ms slow-loop gate is the
  right place to measure whether this costs strength.

## 7. Problems encountered

1. **Shared-machine contention:** the local machine ran the sibling e3b/e3c
   agents' benchmarks concurrently plus user apps (loadavg 8–17). Fixed-depth
   node counts are deterministic and contention-immune, but wall-clock
   timeouts suffer: the stock `search_eval.py bench` (hardcoded 60 s per
   position) timed out once on ref bookexit1 d8 under load (a rerun completed
   EXIT=0; all reported numbers were additionally confirmed by direct UCI
   re-runs). Spot probes needed longer sleeps under load. No movetime-based
   screening was trusted locally (per the batch protocol, those need the
   exclusive window on the measurement machine).
2. **V1–V3 oracle failure at depth 5** (KRK mate-in-3 missed) — see §2; this
   drove the gene sweep and is the main design finding of the experiment.
3. **Python mate solver too slow** for bulk position generation (full DTM
   solve per random position); replaced with a short-circuiting boolean
   forced-mate search for ground truth + an engine A/B probe for behavior.
4. No code problems: no clippy issues, no test failures in the final variant,
   no panics; the stopped-search path (`self.stopped` after a reduced search)
   skips the re-search and unwinds correctly (covered by the pre-existing
   stop-flag/time-limit tests, which pass).

## 8. Cross-reading (sibling logs, read before finalizing)

- **` /Users/thibaut/ws/morue-e3b/E3-LOG.md` (aspiration windows, KEEP,
  −12.52% nodes, byte-identical scores):** their reference bench numbers match
  mine exactly (independent cross-validation). Their diff touches `root()`,
  adds `root_aspiration()`, restructures `search_with_tt` → `search_impl(...,
  aspiration: bool)` and adds a `#[cfg(test)] search_full_window()`; they add
  `ASPIRATION_*` consts **adjacent to my LMR const block** (both after
  `NULL_PATH_MARKER`). My diff does not touch `root()`/the ID loop/
  `search_with_tt`, so the functional overlap is small, but the const block
  and `src/main.rs` test inserts will need a manual merge. Interaction to
  re-measure when combining: aspiration narrows the root window, hence every
  child window `(-beta, -alpha)`, which changes how often my LMR fail-high
  re-search fires (narrower windows → more fail-highs → more re-searches);
  combined node count is not the sum of the two wins.
- **`/Users/thibaut/ws/morue-e3c/E3-LOG.md` (correction histories, KEEP
  pending the pookie @200 ms gate):** their reference numbers also match mine
  exactly. **Conflict warning (they flagged it too):** their `record_correction`
  update site lives in the **same `negamax()` move loop at beta cutoffs that
  my LMR modifies** — combining e3a+e3c needs care there. Note for the merge:
  in my implementation every cutoff score in the loop is post-re-search
  (full-depth) for reduced moves, but reduced *subtrees* contain their own
  cutoffs at reduced depth, which would feed corrhist updates at reduced
  depth. They also rename `search_with_tt` → `search_with_state` (e3b
  restructures the same function — e3b/e3c conflict with each other there,
  not with me), insert consts in the same after-`NULL_PATH_MARKER` spot as my
  LMR block, touch `src/board/` + `src/uci.rs` (unique to them), and updated
  one pre-existing fingerprint test (`test_search_iterative_deepening` score
  50→51) — my diff modifies **no** pre-existing test, but my new pinned node
  counts (15,438 / 9,503 / 55,515 / 129,966) would shift under corrhist and
  need re-measuring in any combination. All three experiments append tests to
  `src/main.rs` (append-order conflicts only).
- Shared helpers: none — each experiment is self-contained in `src/search.rs`
  (+ tests); no shared new helpers were introduced by anyone.

## 9. Files changed (uncommitted)

```
 src/main.rs   | 82 ++++++++++ (3 new LMR tests; no pre-existing test touched)
 src/search.rs | 46 ++++++++++ (LMR consts + negamax move-loop reduction/re-search)
 2 files changed, 126 insertions(+), 2 deletions(-)
```

`src/eval.rs`, `src/board/`, `src/uci.rs`, `src/tt.rs` untouched. No commit,
no push. Raw measurement outputs: `/tmp/e3a_ref_bench.txt`,
`/tmp/e3a_v4_bench.txt`, `/tmp/e3a_selfplay.txt`, `/tmp/e3a_ab_probe_out.txt`,
`/tmp/e3a_mate2_probe.txt`; scratch harnesses `/tmp/e3a_spot.sh`,
`/tmp/e3a_ab_probe.py`, `/tmp/e3a_matebool.py`, `/tmp/e3a_bench_long.py`
(long-timeout bench runner reusing the repo's own `UciEngine` +
`BENCH_POSITIONS`, prepared but not needed — the stock bench completed).

## 10. KEEP/REVERT recommendation vs the pre-registered target

**Recommendation: KEEP** under the task-brief acceptance rule, with the
caveats below for the main agent to adjudicate.

- (a) `cargo test --release`: 142+4 pass, **all pre-existing oracles
  unmodified and green** (mate-in-1/2/3, stalemate, perft, stop-flag); clippy
  clean; three new LMR tests pin the node reduction and the shallow-oracle
  exactness invariant.
- (b) clippy clean. (c) `src/eval.rs` untouched (static MAE identical by
  construction).
- (d) **Target metric: bench nodes −54.1% aggregate at depth 8** (target
  −15%); every position ≤ reference; max score delta +20 cp (flag threshold
  100 cp), 6/7 best moves identical, KRK row byte-identical.
- (e) Self-play vs greedy: 8W 0D 0L.
- **Caveat 1 — wording tension to adjudicate:** `BASELINE_E3.md` §E3-a says
  "−15% or more **at identical scores** on the bench suite"; the task brief
  for this experiment explicitly relaxes that for LMR ("LMR is NOT
  score-exact — do not expect byte-identical scores; the oracle tests +
  tactical delta check are the correctness evidence", flag > 100 cp). Under
  the strict baseline reading the target is **not** met (2/7 positions differ
  by +20 cp, startpos best move differs); under the task-brief reading it is
  met decisively. My measured deltas (max +20 cp, scattered, none negative
  beyond noise) satisfy the brief's guard (d).
- **Caveat 2 — open gate:** the slow-loop guards (search-eval MAE @200 ms
  within +2%, 200 ms match gate) were **not** run locally — they need the
  exclusive measurement window per the batch protocol. LMR is score-inexact,
  so the @200 ms MAE guard is the real open question for KEEP; the fixed-depth
  evidence here is strongly positive on nodes and calm on scores.
- **Caveat 3 — documented heuristic exposure:** mates first visible at depth
  ≥ 6 can be discovered ~1 iteration later than the reference (§6), on top of
  the reference's own approximate fixed-depth mate claims. Mitigations if the
  main agent wants them: raise `LMR_MIN_DEPTH` (each +1 protects one more
  iteration at a measurable node cost — V4's −54% leaves large headroom), or
  add re-search on alpha-raise (V2) on top of V4 (untested combination).
- **Caveat 4 — combination:** re-bench any e3a+e3b / e3a+e3c combination;
  effects are not additive (§8), and my pinned test node counts must be
  re-measured after merging with e3c.

---

### Appendix: exact commands

```
# build / test / lint (worktree /Users/thibaut/ws/morue-e3a)
cargo build --release
cargo test --release
cargo clippy --release --all-targets

# required bench, both binaries, depth 8 (stock tool; completed EXIT=0 on rerun)
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine /Users/thibaut/ws/morue-main-ref/moruesec --depth 8
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine ./target/release/moruesec --depth 8

# UCI spot-check pattern (used throughout; sleep sized to the search)
{ printf 'uci\nisready\nposition fen <FEN>\ngo depth 6\n'; sleep 5; printf 'quit\n'; } | <binary> | grep -E '^info depth|bestmove'

# sanity self-play
~/.local/bin/uv run --with python-chess tools/match.py --engine ./target/release/moruesec --opponent greedy --games 8

# extra due diligence (scratch, /tmp): random-KRK A/B probe at d6/7/8 and
# boolean forced-mate ground-truth solver
~/.local/bin/uv run --with python-chess /tmp/e3a_ab_probe.py <ref> <mine> 30
~/.local/bin/uv run --with python-chess /tmp/e3a_matebool.py "<FEN>" 13
```
