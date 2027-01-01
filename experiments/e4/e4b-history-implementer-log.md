# E4-b LOG — butterfly history tables for quiet move ordering

- Worktree: `/Users/thibaut/ws/morue-e4b` (branch `e4-b`), base main @ ebfe1bd
- Date: 2026-12-31. Implementer: E4-b subagent. Status: **uncommitted diff, not pushed** (per rules).
- Pre-registration: `BASELINE_E4.md` §E4-b (read-only copy at `/Users/thibaut/ws/morue/BASELINE_E4.md`;
  **note: the file was NOT present in this worktree** — only `BASELINE_E3.md` was. No file outside
  this worktree was modified.)
- **Target (pre-registered, fixed):** fixed-depth bench nodes **−10% or more @d8** vs reference.
- **Guards:** oracle suite unchanged; `src/eval.rs` untouched; score deltas flagged if >50cp on any
  bench position; history reset on `ucinewgame` (wired like the TT clear); unit tests for
  update/aging/cap in `src/main.rs`; per-position nodes+scores recorded at d6/d7/d8.

## Result summary (TL;DR)

**KEEP — target met decisively.** Recommended variant **V1** (`[piece][to]` 12x64, gravity bonus
`depth*depth`, entry cap 400, ordering band ≤ 499 so killers keep priority, age-on-new-search on,
node-interval aging off):

- Bench total nodes @d8: **20,270,216 → 11,578,190 = −42.9%** (target −10%).
- @d7 −15.4%, @d6 −14.4%. Every bench position improved at every depth (d8 range −6.6%..−72.2%).
- Even excluding bookexit1 (the reference's d8 ordering cliff, see Problems), d8 is still **−19.2%**.
- **Zero score deltas and zero bestmove changes** vs reference at d6/d7/d8 on all 7 positions
  (guard threshold was >50cp; observed delta: 0cp everywhere).
- Oracle suite: 144 passed / 0 failed (+4/4 UCI integration tests), clippy clean, eval.rs untouched.
- Self-play vs greedy: **8W 0D 0L** (8/8, all checkmates).

## Design and why

Quiet moves today all score 0 in `move_score`, so their relative order is pure move-generator
order — no learning from earlier cutoffs within the search. Killers already exploit "this quiet
cut off at this ply"; history generalizes it to "this quiet cut off *anywhere*, weighted by depth".

Implementation (all in `src/search.rs` unless noted):

- `struct History` with two tables: `piece_to: [[i32; 64]; 12]` (piece index = `color*6 + kind`)
  and `from_to: [[i32; 64]; 64]` (butterfly). Shape genes enable either/both; scores sum when both
  are on.
- **Update**: in `negamax`, on a beta cutoff, `self.history.bonus(board, &m, depth)` is called next
  to the existing killer update. `bonus()` itself re-checks quietness (non-capture, non-promotion)
  so the table invariant lives in one place and is unit-testable; the bonus is `depth*depth`
  (gravity gene) or a flat constant, added with saturation at `HISTORY_CAP`.
- **Ordering**: `move_score` gains a `history: &History` param; plain quiets (non-capture,
  non-promotion) add `history.score(board, m)` = sum of enabled table entries clamped to
  `HISTORY_SCORE_MAX = 499`. Bands become: capture-promotions 1105..=1165 > captures 1004..=1059 >
  killers 500 (+own history, max 999 — still below captures) > promotions 101..=106 > history
  quiets 0..=499 > zero-history quiets 0. This preserves the pre-registered default
  **TT move > captures > killers > history quiets** by construction (TT move is prioritized
  separately via `prioritize`). Note: a quiet with history > 106 can outrank a quiet promotion;
  accepted (promotions are rare; the pre-registration fixes only the TT/captures/killers/history
  order).
- **State lifecycle (guard)**: like the TT, `History` is caller-owned and persists across `go`
  commands within a game: `uci.rs` holds `Arc<Mutex<History>>` next to the TT, passes it through
  `spawn_search` into `search_with_tt` (new `history: &mut History` param), and clears it on
  `ucinewgame` alongside `tt.clear()`. `search()` (used by all tests) creates a fresh table per
  call, so tests stay deterministic. `Searcher` holds `history: &'a mut History` next to `tt`.
- **Aging genes**: `HISTORY_AGE_ON_NEW_SEARCH` halves all entries at the start of each
  `search_with_tt` (fades cutoffs between moves of a game; a no-op on a fresh table, so bench
  behavior is pure within-search accumulation across iterative-deepening iterations).
  `HISTORY_AGE_NODE_INTERVAL` (0 = off) halves every N nodes inside `enter_node` via the runtime
  helper `history_age_due()` (kept out-of-line so the const gene stays flippable without tripping
  clippy's const-comparison lint; the `interval > 0` guard also keeps `is_multiple_of` away from a
  zero divisor).
- Determinism: updates depend only on the search trajectory; aging on the node counter or search
  start. No time/randomness → fixed-depth node counts are exactly reproducible (verified: two
  independent V1 d8 bench runs produced byte-identical numbers).

## Genes and variants measured

| gene | V1 (**recommended**) | V2 | V3 |
|---|---|---|---|
| shape | `piece_to` (12x64) | `from_to` (64x64) | both (summed) |
| bonus | gravity `depth*depth` | gravity `depth*depth` | gravity `depth*depth` |
| entry cap `HISTORY_CAP` | 400 | 400 | 400 |
| ordering band `HISTORY_SCORE_MAX` | 499 | 499 | 499 |
| age on new search | on | on | on |
| age node interval | off (0) | off (0) | off (0) |
| killers > history | yes (by band) | yes | yes |

All variants keep the pre-registered default ordering; only the shape gene varies (the target was
already met by V1, so bonus/cap/aging genes were left at their defaults — see Problems for why
more sweeping was not needed).

## Verification

### Reference validity spot-check

`/Users/thibaut/ws/morue-main-ref/moruesec` ships as a bare binary (no src to diff). Spot-check:
built this worktree **unmodified** (`cargo build --release`) and benched it — node counts, scores
and bestmoves are **byte-identical to the reference at d6/d7/d8 on all 7 positions**
(`e4b-raw/base-bench-d678.txt` vs `e4b-raw/ref-bench-d678.txt`). The reference is valid.

### Tests and clippy (final code = V1 genes)

- `cargo test --release`: **144 passed, 0 failed, 6 ignored** (150 total in src/main.rs, including
  5 new history tests) + **4/4** in `tests/uci_cli.rs`. Includes the pre-existing mate-in-N,
  stalemate and perft oracles — all unchanged and green.
- `cargo clippy --release --all-targets`: **clean** (no warnings, no errors).
- New unit tests in `src/main.rs` (`mod tests`): `test_history_bonus_only_for_quiets` (update
  gating: quiet earns, capture/promotion don't), `test_history_entries_are_move_specific`
  (piece/target separation, shape-agnostic), `test_history_bonus_accumulates_and_caps` (linear
  accumulation below cap; saturation at `min(CAP*tables, SCORE_MAX)`; band < 500 killers),
  `test_history_aging_halves_entries` (integer halving + fresh-table no-op),
  `test_history_clear_resets_tables` (the `ucinewgame` reset).
- `src/eval.rs` untouched (`git diff --stat` shows only `src/search.rs`, `src/uci.rs`,
  `src/main.rs`).

### Fixed-depth bench vs reference (the decision metric)

Command (run from the worktree; `uv` per repo rules):

    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth {6,7,8}

`bench` sends `ucinewgame` before every position, so TT **and history** start empty per position;
each position is one `go depth N` (iterative deepening 1..N inside one search). Node counts are
deterministic and contention-immune; **nps columns are recorded but flagged NOISY** (siblings
building concurrently) and were not used for any decision.

Per-position nodes (score and bestmove identical to reference in every cell — no >50cp flags, in
fact no delta at all):

**d6** (reference total 1,492,019)

| position | ref | V1 | Δ | V2 | Δ | V3 | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 63,444 | 44,155 | −30.4% | 44,836 | −29.3% | 44,183 | −30.4% |
| kiwipete | 780,305 | 651,921 | −16.5% | 664,222 | −14.9% | 652,013 | −16.4% |
| bookexit1 | 224,920 | 208,151 | −7.5% | 207,717 | −7.6% | 208,261 | −7.4% |
| bookexit2 | 209,849 | 172,904 | −17.6% | 173,534 | −17.3% | 172,921 | −17.6% |
| krk (depth 5, mate) | 15,438 | 14,421 | −6.6% | 15,551 | **+0.7%** | 14,455 | −6.4% |
| pawn_endgame | 2,311 | 2,273 | −1.6% | 2,306 | −0.2% | 2,268 | −1.9% |
| tactical | 195,752 | 183,009 | −6.5% | 183,302 | −6.4% | 183,009 | −6.5% |
| **TOTAL** | **1,492,019** | **1,276,834** | **−14.4%** | **1,291,468** | **−13.4%** | **1,277,110** | **−14.4%** |

**d7** (reference total 5,574,761)

| position | ref | V1 | Δ | V2 | Δ | V3 | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 600,631 | 383,145 | −36.2% | 379,649 | −36.8% | 370,758 | −38.3% |
| kiwipete | 2,478,141 | 2,210,169 | −10.8% | 2,239,914 | −9.6% | 2,214,376 | −10.6% |
| bookexit1 | 909,389 | 833,450 | −8.4% | 811,386 | −10.8% | 827,440 | −9.0% |
| bookexit2 | 717,059 | 557,343 | −22.3% | 572,500 | −20.2% | 558,031 | −22.2% |
| krk | 15,438 | 14,421 | −6.6% | 15,551 | **+0.7%** | 14,455 | −6.4% |
| pawn_endgame | 4,176 | 3,428 | −17.9% | 3,888 | −6.9% | 3,421 | −18.1% |
| tactical | 849,927 | 716,278 | −15.7% | 725,169 | −14.7% | 714,934 | −15.9% |
| **TOTAL** | **5,574,761** | **4,718,234** | **−15.4%** | **4,748,057** | **−14.8%** | **4,703,415** | **−15.6%** |

**d8** (reference total 20,270,216) — the pre-registered target depth

| position | ref | V1 | Δ | V2 | Δ | V3 | Δ |
|---|---|---|---|---|---|---|---|
| startpos | 954,590 | 673,639 | −29.4% | 665,244 | −30.3% | 659,394 | −30.9% |
| kiwipete | 5,344,247 | 4,833,953 | −9.5% | 4,901,640 | −8.3% | 4,838,091 | −9.5% |
| bookexit1 | 9,050,605 | 2,517,751 | −72.2% | 2,635,280 | −70.9% | 2,525,700 | −72.1% |
| bookexit2 | 2,149,114 | 1,695,628 | −21.1% | 1,705,220 | −20.7% | 1,693,274 | −21.2% |
| krk | 15,438 | 14,421 | −6.6% | 15,551 | **+0.7%** | 14,455 | −6.4% |
| pawn_endgame | 5,950 | 5,312 | −10.7% | 5,341 | −10.2% | 5,032 | −15.4% |
| tactical | 2,750,272 | 1,837,486 | −33.2% | 1,866,345 | −32.1% | 1,837,943 | −33.2% |
| **TOTAL** | **20,270,216** | **11,578,190** | **−42.9%** | **11,794,621** | **−41.8%** | **11,573,889** | **−42.9%** |

Scores/bestmoves (identical for ref, V1, V2, V3 at every depth): d8 = cp0 e2e4 / cp25 d5e6 /
cp20 d4b3 / cp-10 b1c3 / mate3 e2f3 / cp95 e2e3 / cp5 b1c3; d7 = cp35 e2e4 / cp45 d5e6 / cp45
d4b3 / cp-5 b1c3 / mate3 / cp95 / cp10 b1c3; d6 = cp0 b1c3 / cp70 e2a6 / cp35 d4b3 / cp-15 b1c3 /
mate3 / cp95 / cp5 b1c3. **Score-delta guard: no position exceeded 0cp, let alone 50cp.**

Target reading, stated honestly: the suite **total** @d8 is −42.9% (V1) — target met. Per
position, V1 @d8 ranges −6.6%..−72.2%; kiwipete (−9.5%) and krk (−6.6%) are individually below
−10% while the other five are far above. V1 improves every position at every depth; only V2
regresses one cell (krk +0.7%).

Direct UCI spot-check (sleep pattern, cross-validates the bench driver):

    { printf 'uci\nisready\nposition fen <startpos>\ngo depth 6\n'; sleep 5; printf 'quit\n'; } \
      | target/release/moruesec | grep -E '^info depth|bestmove'
    → info depth 6 score cp 0 nodes 44155 / bestmove b1c3   (matches V1 d6 startpos exactly)

Determinism check: a second, independent V1 d8 bench run reproduced every node count exactly
(`e4b-raw/final-verify.txt`).

### Self-play sanity

    ~/.local/bin/uv run --with python-chess tools/match.py --engine target/release/moruesec \
        --opponent greedy --games 8
    → 8W 0D 0L 0E, 8.0/8 = 100% (all wins by checkmate, 13–31 plies; 4 as white, 4 as black)

No losses, no errors. (movetime-based, so treated as a sanity check only, not a strength metric.)

## Problems and notes

1. **`BASELINE_E4.md` missing from the worktree** (only `BASELINE_E3.md` present). Read it
   read-only from `/Users/thibaut/ws/morue/BASELINE_E4.md`; the E4-b section matched the task
   prompt exactly (target −10% @d8, guards as listed). Nothing outside this worktree was modified.
2. **clippy `absurd_extreme_comparisons` (deny)** fired on the inline const guard
   `HISTORY_AGE_NODE_INTERVAL > 0` (const 0 = u64 min). Fixed by moving the check into the runtime
   helper `history_age_due(nodes, interval)`; behavior identical, gene still flippable.
3. **bookexit1 d8 cliff in the reference**: reference nodes jump 909,389 (d7) → 9,050,605 (d8),
   ~10x, vs ~3–4x for other positions — an ordering cliff at d8 that history ordering smooths
   (−72%). Honesty check excluding it: V1 d8 total without bookexit1 = 9,060,439 vs reference
   11,219,611 = **−19.2%**, still well past the −10% target. The gain is not an artifact of one
   position.
4. **Gene sweeping stopped early**: V1 met the target by 4x, so bonus/cap/aging genes were left at
   their pre-registered defaults and only the shape gene (explicitly listed as "to try") was
   swept (V1/V2/V3). V1 vs V3 differ by ≤0.3% at every depth (deterministic but negligible; V3
   does twice the per-node lookup/update work and uses 19KB vs 3KB of table memory — V1 preferred
   for the @200ms pookie gate). V2 is consistently slightly worse and regresses krk.
5. nps numbers in all raw logs are **noisy** (concurrent sibling builds) and were not used.

## Cross-reading / merge-conflict points

Sibling `E4-LOG.md` files did **not exist yet** at cross-reading time (e4a/e4c still running);
conflict analysis below is from their **uncommitted diffs, read-only** (re-check their logs at
merge time):

- **e4a (PVS)** — `src/search.rs` only (+32/−1): rewrites the `negamax` move loop (full-window vs
  scout). My diff touches the same loop: the `order_moves(..., self.history)` call just above it
  and the `self.history.bonus(...)` line in the cutoff branch inside it → **textual conflict
  expected in `negamax`**. Semantic notes for the merger: a scout fail-high reaches the same cutoff
  branch, so it earns the bonus exactly once per returned cutoff; e4a's stopped-scout path returns
  before the cutoff branch, so aborted searches never update history (correct). PVS benefits from
  better ordering, so the combination should be re-benched (per BASELINE_E4 merge policy).
- **e4c (SEE)** — `src/search.rs` + `src/board/mod.rs` + `src/main.rs` + new `src/see.rs`:
  rewrites `move_score`'s capture band (SEE-based, 956..1049) and its band comment while keeping
  the old `move_score(board, m, killers)` / `order_moves` signatures → **direct textual conflict**
  with my signature change (added `history: &History`) and my quiet `else if` branch; both branches
  also append tests at the end of `mod tests` in `src/main.rs` → **tail conflict**. Semantic
  compatibility: e4c's capture band (956..1049) stays above killers (500) > history band (≤499),
  so the band invariants compose; e4c's quiescence SEE pruning changes which moves are searched,
  so history updates shift — re-bench the combination.
- Both siblings keep `search_with_tt`'s old signature; my added `history: &mut History` param
  (call sites: `uci.rs::spawn_search` only) will need a corresponding merge edit if either branch
  changes that signature.

## Recommendation

**KEEP V1** (leave the worktree diff as-is: `HISTORY_USE_PIECE_TO = true`,
`HISTORY_USE_FROM_TO = false`, gravity bonus, cap 400, band 499, age-on-new-search on,
node-interval aging off):

- Pre-registered target **met**: −42.9% bench nodes @d8 (suite total), −15.4% @d7, −14.4% @d6;
  −19.2% @d8 even excluding the bookexit1 cliff.
- All guards green: oracles unchanged (144+4 tests), clippy clean, eval.rs untouched, **0cp score
  deltas / identical bestmoves everywhere**, history reset on `ucinewgame`, 5 new unit tests.
- Self-play 8/8 vs greedy.
- V3 (both tables) is an acceptable alternative if the reviewer prefers the classic butterfly
  (within 0.3% on nodes); V2 (from-to only) is not recommended (slightly worse, regresses krk).

## Reproduction

    cd /Users/thibaut/ws/morue-e4b
    cargo test --release                       # 144 passed + 4 integration
    cargo clippy --release --all-targets       # clean
    cargo build --release
    ~/.local/bin/uv run --with python-chess tools/search_eval.py bench \
        --engine target/release/moruesec --depth 8
    ~/.local/bin/uv run --with python-chess tools/match.py \
        --engine target/release/moruesec --opponent greedy --games 8

Raw outputs: `e4b-raw/` (uncommitted): `ref-bench-d678.txt`, `base-bench-d678.txt`,
`v1-bench-d678.txt`, `v2-bench-d678.txt`, `v3-bench-d678.txt`, `final-verify.txt`,
`selfplay-v1.txt`, `test-clippy-v1*.txt`, `compare.py` (table generator).

---

## Addendum (2026-12-31, post-gate read-only phase) — gate statistics, diff re-review, recommendation

Context: the pookie @200ms movetime gate completed (main vs E4-b: SF1800
21.5/40 vs 21.5/40; SF2500 5.5/40 vs 6.0/40; pooled 27.0/80 vs 27.5/80).
A CPU throttle then halted all local engine work; this addendum is
read-only analysis (no engine execution, no commits/pushes). Full
deliverable: `VERDICT.md`; raw stats: `e4b-raw/gate-stats.txt` +
`e4b-raw/gate_stats.py`.

**Exact gate statistics** (two-proportion z on score rates, pre-registered
tool; cross-checked with chi2, Fisher exact and exact binomial on the
doubled half-point scale, and a Mantel-Haenszel stratified combination):

| comparison | main | E4-b | diff | z | two-sided p | p(regression) | p(improvement) |
|---|---|---|---|---|---|---|---|
| SF1800 | 21.5/40 (53.75%) | 21.5/40 (53.75%) | +0.000 pp | 0.000 | 1.0000 | 0.5000 | 0.5000 |
| SF2500 | 5.5/40 (13.75%) | 6.0/40 (15.00%) | +1.250 pp | +0.159 | 0.8734 | 0.5633 | 0.4367 |
| pooled | 27.0/80 (33.75%) | 27.5/80 (34.375%) | +0.625 pp | +0.083 | 0.9335 | 0.5332 | 0.4668 |
| MH combined (both levels) | — | — | — | +0.129 | 0.8971 | — | — |

- Pre-registered criterion (e) ("no significant regression, p>0.05 at both
  levels and pooled"): **PASS as written** (regression p = 0.500/0.563/
  0.533). No significant improvement in either direction either — the gate
  is **inconclusive, not negative**.
- Power: MDE at this design is ~15 pp (significance) to ~21–31 pp (80%
  power) at n=40–80/arm; the observed +0.625 pp is 0.08 SE and would need
  ~90,000 games/arm to resolve at 80% power. The gate only rules out
  large (≳15 pp) effects.
- A4 note: the search-MAE@200ms screen (A4 band: MAE ≤ +2%, Spearman
  ≥ −0.01) is a guard whose result was **not reported** with the gate
  numbers; its status is unknown to the implementer (commit b7cbec9 lists
  it as PENDING). BASELINE_E4 A4 states the decisive strength criterion
  remains the @200ms slow-loop gate (rule e), which has now run.

**Diff re-review (commit b7cbec9, read-only; diff stat verified identical
to the measured worktree diff, 319+/21−):** no correctness defects found.
Update gating, band invariants (captures ≥1004 > killer+history ≤999 >
history quiets ≤499), state lifecycle (fresh per `search()`; caller-owned +
aged once per `go`; `Arc<Mutex<History>>` cleared on `ucinewgame`, lock
order tt→history, worker stopped first), determinism (no clock/random;
byte-identical repro), and the 5 appended unit tests all verified.
Minor accepted observations: history quiets can outrank quiet promotions;
quiescence orders but never updates history (consistent with killers);
`piece_index` couples to enum declaration order (no persisted state);
M1 band overlap with E4-c SEE (999 vs 956) is a combination-time condition,
as the independent review scoped.

**Recommendation (full text in `VERDICT.md`): KEEP** — every pre-registered
acceptance clause (a)–(f) is satisfied, including rule (e) as written; the
gate null is underpowered (MDE ~15 pp vs observed 0.625 pp), so parking on
it would be noise-driven. Conditions: apply M1/M2 at combination time; run
the A4 MAE@200ms screen before merge if unrun; spend no further slow-gate
time on 40-game match blocks (underpowered by design). If the merge bar is
demonstrated movetime gain instead, the honest status is "unproven, not
refuted" → hold pending the MAE screen and/or the prepared local
fixed-depth A/B, not NO-MERGE.

**Prepared but NOT executed** (awaiting CPU token; jobs ≤ 2 per throttle):
local deterministic fixed-depth A/B, candidate as engine A, d5 then d7, on
a documented local book-exit reconstruction (`book_exits20.fen` /
`sample_dev.tsv` are pookie-only) plus `tools/endgame_suite.fen`; scripts:
`e4b-raw/run_ab.sh`, `e4b-raw/make_book_exits_local.py`. No Syzygy
locally, so endgames would play out to mate or the MAX_PLIES cap instead of
TB adjudication. Log branch/PR with the verdict: content prepared, push
HELD per the master's read-only instruction.

---

## Master decision (2026-12-31, binding): **PARK** — standalone line retired

The master overrode the implementer's KEEP recommendation (see `VERDICT.md`
§3, preserved as the record): under the binding eval-first /
strength-conversion philosophy, an underpowered null gate is not a KEEP.
There is no positive strength-conversion evidence (SF1800 exactly even,
SF2500 +1.25 pp, pooled +0.625 pp, p = .9335) and the local fixed-depth
strength-conversion A/B was stopped incomplete by the CPU throttle before
any engine execution. **E4-b is recorded PARK, not merge-eligible; the
standalone line is retired** — no further engine runs, no more n=40 slow
gates. Any future retry requires a new pre-registered powered/paired
design (master requirement; see `VERDICT.md` §4). The parked code remains
on `origin/e4-b` (`b7cbec9`), unmerged. Docs PR published from branch
`e4-b-park-docs` carrying `VERDICT.md` (as `experiments/e4/e4b-verdict.md`),
this log, and the exact gate statistics (`experiments/e4/e4b-gate-stats.*`).
