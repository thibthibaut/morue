# E4-e LOG — make/unmake with undo info instead of full Board clone

- Worktree: `/Users/thibaut/ws/morue-e4e` (branch `e4-e`, from `main` @ 3c3eb35)
- Date: 2026-12-31. Machine: dev Apple Silicon, **siblings building
  concurrently** — all numbers below use the contention-immune protocol
  (below). Local only; no commit, no push, nothing outside the worktree.
- Direction chosen: **(a) make/unmake with undo info instead of the full
  Board clone** — applied where PERF-1 pointed (legality checking inside
  `generate_legal_moves`), plus two measured sub-experiments
  (traversal make/unmake; pieces-only legality make). Directions (b)
  (faster `is_square_attacked`) and (c) were NOT implemented; (b) is
  now the top remaining lever (see §6).
- Files changed: `src/board/mod.rs`, `src/main.rs` (tests only).
  `src/search.rs` and `src/eval.rs` are **untouched** in the final
  state (a search.rs traversal refactor was built, measured neutral,
  and reverted — see §4).

## 1. Measurement protocol

- Bench: `tools/search_eval.py bench --depth 7`, best-of-5, **interleaved**
  ref/cand run pairs (ref, cand, ref, cand, …) so contention noise hits
  both engines evenly; report the **median** time per position.
  Helper: `experiments/e4/bench5.py` (also verifies that depth/nodes/
  score/bestmove are identical across ALL runs of BOTH engines).
- Reference binary: `/Users/thibaut/ws/morue-main-ref/moruesec`.
- Noise floor (fresh `main` build vs reference, two sessions):
  TOTAL ratio 0.984 / 1.012, median-of-position-medians **1.000**;
  position medians stable to ~3%. Per the mission rule, <10%
  differences vs reference are treated as noise; controlled A/B pairs
  (same protocol, both binaries built here) resolve smaller effects —
  they measured a true null at exactly 1.000 (§4), so a reproducible
  0.94–0.95 A/B ratio (§5) is signal, not noise.
- Correctness = semantics preservation: depth/nodes/score/bestmove
  byte-identical to the reference at depths 5, 6, 7, 8 on all 7 bench
  positions, plus the full oracle suite (§7).

## 2. Profiling evidence (baseline)

`sample` on kiwipete `go depth 9` (~8.4 s of search-thread time),
self time by top of stack — full output `experiments/e4/profile-baseline.txt`:

| frame | samples | share |
|---|---|---|
| `Board::attackers_to` | 2702 | 32% |
| `Board::is_legal_move` | 2148 | 26% (incl. inlined `king_square` scans) |
| `Board::make_move` | 751 | 9% (incl. the 160-byte Board clone) |
| `BasicEval::evaluate` + `piece_square_value` | 755 | 9% |
| malloc/free family (Vec allocs) | ~800 | 10% |
| `quiescence` self / `generate_piece_moves` / `generate_legal_moves` | 612 | 7% |

Confirms PERF-1: the legality-check complex (`is_legal_move` +
`make_move` + `attackers_to` called from it) dominates search time.

## 3. Stage 1+2 — legality check via scratch make/unmake — **KEEP**

**Change** (`src/board/mod.rs`):
- New `Undo` struct + `Board::make_move_inplace` / `unmake_move`:
  in-place move application with saved undo info (pieces, key, castling
  rights, en passant, counters, turn). `make_move` is now a thin
  wrapper (`clone` + `make_move_inplace::<true>`) — **one
  implementation** of move application shared by all paths, so the
  existing Zobrist key oracles and perft tests validate the new code
  directly.
- `generate_legal_moves` / `generate_legal_captures` keep their `&self`
  signatures (tests/perft/uci unchanged) but delegate to new
  `pub(crate) ..._inplace` variants: **one** scratch clone per
  generation call, then each pseudo-legal move is made and unmade on
  the scratch — instead of a full Board clone **per pseudo-legal
  move**.
- The mover's king square is computed **once per call** instead of
  scanned per move; king moves re-scan on the post-move board to keep
  `king_square`'s exact scan-order semantics (matters only for invalid
  multi-king FENs; exact everywhere).

**Measured** (vs reference, best-of-5 interleaved, three sessions;
`experiments/e4/bench-stage2-legality-makeunmake.txt` holds session 2):

| position | session 1 | session 2 | session 3 (post-revert re-check) |
|---|---|---|---|
| startpos | 0.842 | 0.838 | 0.811 |
| kiwipete | 0.827 | 0.829 | 0.827 |
| bookexit1 | 0.845 | 0.838 | 0.853 |
| bookexit2 | 0.649 | 0.652 | 0.645 |
| tactical | 0.792 | 0.794 | 0.794 |
| **TOTAL** | **0.787** | **0.788** | **0.785** |

Identity OK in every run. **−21% total time, far above noise.**
Profile after the change (`experiments/e4/profile-stage2.txt`):
`is_legal_move` self time 2148 → 535 samples (−75%); `make_move`'s
clone is gone from the legality path.

## 4. Stage 3 — search traversal make/unmake — **REVERTED (measured neutral)**

Built and fully validated: `search.rs` threaded a single `&mut Board`
through root/negamax/quiescence with `make_move_inplace`/
`unmake_move` per tree edge (and in-place null move), zero Board
clones in the entire search. All tests passed, identity OK.

**Measured A/B vs the stage-2 binary** (interleaved best-of-5, two
sessions; `experiments/e4/bench-stage3-vs-stage2.txt`): TOTAL ratio
**1.000 / 0.994**, median-of-position-medians **1.000** — a clean
null. Reason: the Board is only 160 bytes; the clone is cheap next to
the make/update work, and `unmake_move` gives back about what the
clone saved. The traversal clone was never implicated by PERF-1.

**Reverted** to keep the diff minimal and avoid merge surface with the
sibling E4-a/E4-b branches that also edit `negamax`. The code is
preserved at `experiments/e4/search-stage3.rs` (binary
`experiments/e4/moruesec-stage3`) if the main agent wants to re-test
it on the quiet remote machine.

## 5. Stage 2b — pieces-only make for the legality path — **KEEP (marginal)**

The stage-2 profile showed `make_move_inplace` still doing full
Zobrist key / rights / counter updates on the scratch — work the
king-safety check never reads (it inspects only piece placement).

**Change**: `make_move_inplace<const FULL: bool>` /
`unmake_move<const FULL: bool>` — `FULL=false` updates/restores only
the piece placement; `FULL=true` is the full make. One shared
monomorphized implementation (no duplicated move logic);
`is_legal_move_inplace` uses `::<false>`, the `make_move` wrapper
uses `::<true>`.

**Measured A/B vs the stage-2 binary** (two sessions;
`experiments/e4/bench-stage2b-vs-stage2.txt`):

| position | session 1 | session 2 |
|---|---|---|
| startpos | 0.967 | 0.967 |
| kiwipete | 0.950 | 0.940 |
| bookexit1 | 0.964 | 0.965 |
| bookexit2 | 0.923 | 0.925 |
| tactical | 0.935 | 0.948 |
| **TOTAL** | **0.946** | **0.943** |

Identity OK in both. ~5% total, **below the 10% vs-reference noise
threshold**, but reproducible per-position across two independent
interleaved sessions (the same protocol measured stage 3 as a true
1.000 null), semantically conservative, and covered by round-trip
tests for both `FULL` modes. Kept; flagged as marginal — dropping the
const generic (reverting `is_legal_move_inplace` to a full make) is a
safe fallback if the main agent prefers the minimal diff.

## 6. Final result vs reference — **KEEP recommendation**

Best-of-5 interleaved, median per position, depth 7
(`experiments/e4/bench-final-vs-ref.txt`), identity OK:

| position | ref median | e4-e median | ratio |
|---|---|---|---|
| startpos | 0.370 s | 0.280 s | 0.757 |
| kiwipete | 3.200 s | 2.470 s | 0.772 |
| bookexit1 | 0.680 s | 0.540 s | 0.794 |
| bookexit2 | 1.410 s | 0.860 s | 0.610 |
| krk | 0.020 s | 0.020 s | 1.000 (too short to measure) |
| pawn_endgame | 0.020 s | 0.020 s | 1.000 (too short to measure) |
| tactical | 0.960 s | 0.730 s | 0.760 |
| **TOTAL** | **6.660 s** | **4.920 s** | **0.739** |

**−26% total fixed-depth time, byte-identical nodes/scores/bestmoves
at depths 5–8.** Same node counts ⇒ same strength at fixed depth; the
win is pure speed (deeper depth at equal movetime on the quiet
machine).

**Remaining lever (not implemented, direction (b))**: after this
change `attackers_to` is the top self-time frame (~2900 samples,
~40% of search thread; it still collects ALL attackers into an
allocated `Vec` with no early exit). An early-exit
`is_square_attacked` with precomputed knight/king leap tables is the
next attack, worth roughly the same order as this whole change.

## 7. Guards (all verified in the final state)

- `cargo test --release`: **141 passed** (139 pre-existing + 2 new),
  + 4 `tests/uci_cli.rs`; the 6 ignored deep perft oracles pass when
  run explicitly (`--bin moruesec -- --ignored`). Debug `cargo test`
  also passes.
- New tests in `src/main.rs` (repo convention):
  `test_make_unmake_round_trip` (full and pieces-only make/unmake
  restore exact FEN + key for every pseudo-legal move across 7
  positions incl. castling/ep/promotion/pins; full make matches
  clone-based `make_move` exactly) and
  `test_inplace_legal_gen_matches_clone_based` (in-place legal gen ==
  clone-based wrapper, same order, board untouched afterwards).
- `cargo clippy --release --all-targets`: **0 warnings**.
- `eval.rs` untouched; `search.rs` untouched in the final state
  (`git diff --name-only`: `src/board/mod.rs`, `src/main.rs`).
- No new `unwrap`/`expect`/`panic!` in non-test code; the two
  pre-existing castling `assert!`s are preserved verbatim (status quo).
- No commit, no push; HEAD still 3c3eb35. Array board throughout; no
  bitboards, no new tables (deviation from the mission's table
  suggestion: none needed — the win came from removing work, not from
  precomputed tables).

## 8. Artifacts (`experiments/e4/`, uncommitted)

- `bench5.py` — interleaved best-of-N bench + identity checker;
  `profile.py` — `sample`-based profiler driver.
- `profile-baseline.txt`, `profile-stage2.txt` — profiling evidence.
- `bench-baseline-main-vs-ref.txt`, `bench-stage2-legality-makeunmake.txt`,
  `bench-stage3-vs-stage2.txt`, `bench-stage2b-vs-stage2.txt`,
  `bench-final-vs-ref.txt` — raw bench outputs.
- `search-stage3.rs`, `moruesec-stage2`, `moruesec-stage2-final`,
  `moruesec-stage3` — preserved reverted/ablated binaries and the
  stage-3 search.rs for optional remote re-verification.
