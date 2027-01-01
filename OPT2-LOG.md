# OPT2 LOG — hot-path allocation audit and measured optimization

- Date: 2027-01-01 (local Mac, Apple M1, 8 CPUs, macOS 15.7.7, Rust 1.95.0)
- Worktree: `/Users/thibaut/ws/morue-opt2`, branch `opt-2`
- Base: `main` @ `7c895da`
- Reference: `/Users/thibaut/ws/morue-main-ref/moruesec`
- Binding constraints: simple/readable/lean diffs, offset array board, zero
  dependencies, minimum dynamic allocation in hot paths, honest negative
  results, and simplicity as a merge criterion.

## 1. Baseline identity and an important E4-e distinction

A fresh release build of the requested `main` worktree and the supplied
reference have the same SHA-256:

```text
ddb9027fc73b8d7ddbd6f164ac690620452fa44687acbedc3456223956e89f1c  moruesec-main
ddb9027fc73b8d7ddbd6f164ac690620452fa44687acbedc3456223956e89f1c  morue-main-ref/moruesec
```

**E4-e is not in this `main`.** It is a separate merge candidate at
`e4-e` @ `199701e`; `main` still has the older clone-per-legality-check
implementation. This round therefore profiles and changes the actual
requested `main`, and does not silently merge E4-e. Its post-change ~40%
attack figure is not assumed to apply to this baseline. Re-profile after
any E4-e combination.

The final retained engine diff is three source files, 72 insertions and
17 deletions (including one stale test-comment fix). `src/eval.rs`, the
TT, UCI transport, dependencies, and board representation are untouched.
The final release binary SHA-256 is:

```text
4235392c6ef2f1f3b5544fbdcbdd9552b2355028d9fd6eab45b81cef01090ec2  moruesec-final
```

A comment-only rebuild produced the identical binary hash, so all binary
measurements below apply to the exact final source.

## 2. Measurement methods and noise discipline

- `cargo-flamegraph` 0.6.13 is installed. A `--demo` capture succeeded but
  contained only 13 samples and was not used for decisions. A scripted UCI
  flamegraph capture produced no usable profile before its 240 s timeout;
  it was killed and discarded. Meaningful profiles below use direct
  `/usr/bin/sample <pid> 5 1` (1 ms interval) on the running release binary.
- Search baseline command (the requested depth-8 suite):

  ```bash
  ~/.local/bin/uv run --with python-chess \
    /Users/thibaut/ws/morue/tools/search_eval.py bench \
    --engine /Users/thibaut/ws/morue-opt2/target/opt2/moruesec-main --depth 8
```

- Eval input is the first TSV field of all 46,553 rows of
  `/tmp/sample_dev.tsv`. The profile repeats those FENs 20 times (931,060
  evaluations) so the process lives long enough to sample. Eval scores are
  also compared byte-for-byte over the original 46,553 positions.
- Timing A/B is interleaved ref/cand with order alternated across runs and
  positions. Reported values are medians of five wall-clock samples per
  position. Short rows (<0.05 s) are excluded from the median-of-position-
  ratios; they remain in the displayed total sums for reproducibility.
- **All wall timings are noise-flagged.** Other agents' builds and self-play
  jobs ran throughout. `uptime` and `/usr/bin/time -l` context-switch counts
  are recorded below. Fixed-depth nodes/scores/bestmoves are the
  contention-immune correctness evidence; no noisy timing is presented as a
  clean exclusive-machine result.
- Allocation counts use a temporary `GlobalAlloc` counter in ignored copies
  under `target/opt2/`. The instrumentation is not in the candidate diff and
  its atomic overhead is not used for timing. It counts allocation events
  and requested bytes for the same seven-position depth-5 suite and eval
  input.

Raw sample reports, JSON rows, scripts, logs, and preserved experimental
binaries are under ignored `target/opt2/`; the tables below are self-contained.

## 3. Current-main profiling evidence

### 3.1 Depth-8 search baseline

| position | depth reached | nodes | score | bestmove |
|---|---:|---:|---:|---|
| startpos | 8 | 954,590 | cp 0 | e2e4 |
| kiwipete | 8 | 5,344,247 | cp 25 | d5e6 |
| bookexit1 | 8 | 9,050,605 | cp 20 | d4b3 |
| bookexit2 | 8 | 2,149,114 | cp -10 | b1c3 |
| krk | 5 (mate found) | 15,438 | mate 3 | e2f3 |
| pawn_endgame | 8 | 5,950 | cp 95 | e2e3 |
| tactical | 8 | 2,750,272 | cp 5 | b1c3 |

That run took 85.49 s wall / 54.60 s CPU with load average 31.56→18.88
and 103,896 involuntary context switches. It is used for identity only,
not as a clean speed baseline.

### 3.2 Search sample — Kiwipete depth 8

Five-second sample; 4,169 samples on the search worker (main and stdin
threads excluded from the denominator). Search wall time was 16.911 s;
load was 18.58→17.79. These are **top-of-stack self samples**, not
inclusive recursive time, and shares are not additive.

| top frame | samples | worker share |
|---|---:|---:|
| `Board::attackers_to` | 1,176 | 28.21% |
| `Board::is_legal_move` | 1,041 | 24.97% |
| `Board::make_move` | 344 | 8.25% |
| `BasicEval::evaluate` | 330 | 7.92% |
| `piece_square_value` | 79 | 1.89% |
| `Searcher::quiescence` | 147 | 3.53% |
| `generate_piece_moves` | 130 | 3.12% |
| `move_score` | 29 | 0.70% |
| `_nanov2_free` | 74 | 1.78% |
| `nanov2_malloc_type` | 51 | 1.22% |
| `_malloc_zone_malloc` | 40 | 0.96% |
| `RawVecInner::finish_grow` | 32 | 0.77% |

Selected verbatim report excerpt:

```text
Sort by top of stack, same collapsed (when >= 5):
        moruesec::board::Board::attackers_to ...        1176
        moruesec::board::Board::is_legal_move ...       1041
        moruesec::board::Board::make_move ...            344
        ...BasicEval...evaluate ...                      330
        moruesec::search::Searcher::quiescence ...       147
        moruesec::board::piece::generate_piece_moves ... 130
        _nanov2_free ...                                  74
        nanov2_malloc_type ...                            51
```

This supports attack detection, legality checking, and allocation removal
as the levers. It does not support the claim that move generation alone is
92% of this binary's search time.

### 3.3 Eval batch sample

Two-second sample of the 20× batch; 1,684 total samples, process wall time
2.696 s, load 17.16 throughout.

| top frame | samples | share |
|---|---:|---:|
| `write` (one score line per position) | 440 | 26.13% |
| `BasicEval::evaluate` + `piece_square_value` | 314 | 18.65% |
| `Board::from_fen` self | 203 | 12.05% |
| `zobrist::compute_key` | 117 | 6.95% |
| `split_whitespace::next` | 63 | 3.74% |
| `memchr_aligned` | 60 | 3.56% |

The single 46,553-position batch took only 0.18 s wall (0.08 s user +
0.08 s sys), too short for stable timing. The batch profile is dominated
by output, FEN parsing, and initial key computation; BasicEval itself is
significant but allocation-free. No eval rewrite is hidden in this PR, and
parser/I/O cost is not misreported as eval cost.

## 4. Allocation audit

| site | audit finding | disposition |
|---|---|---|
| `generate_*` move lists | `Vec<Move>` allocation and iterator/`collect` allocation per generation call; dominant remaining byte volume | Stack `MoveList` attempted and **REVERTED** after a measured regression (§5.4); original lean `Vec` code retained |
| `Searcher::path` | `vec![root]` once per search plus amortized growth; **not** an allocation on every push/pop | Retained change: `[u64; MAX_PLY + 2]` + length (816 B), no heap (§5.2) |
| `is_square_attacked` | Called `attackers_to`, allocating and collecting every attacker with no early exit | Retained change: shared callback scan, boolean path stops at first hit and allocates nothing (§5.1) |
| `attackers_to` explicit list callers | Perft stats/tests need every attacker and its existing order | Still returns `Vec<i32>`; now uses the same scan and preserves order |
| `order_moves` | Additional find: `sort_by_cached_key` creates a temporary indexed `Vec` | Retained one-line stable `sort_by_key`; no index Vec and equal-key order is preserved (§5.3) |
| TT entries | One table allocation per search | Untouched, explicitly allowed |
| UCI channels/strings | Session/command-level allocations | Untouched, explicitly allowed |
| FEN parser/eval batch | Parser strings/Vecs and per-line output allocate | Outside the search-hot-path scope; eval allocation events unchanged |
| Tests | Test-only allocations | Untouched, explicitly allowed |

## 5. Incremental experiments

All A/B rows below also passed depth/nodes/score/bestmove identity on every
run. Each timing row is contested and therefore provisional.

### 5.1 Shared early-exit attack scan — **KEEP**

`scan_attackers` is now the single attack implementation. Its callback
returns true to stop; `is_square_attacked` stops at the first attacker,
while `attackers_to` collects all hits in the original pawn/knight/king/
sliding order. This avoids duplicated attack logic.

Isolated stage A versus main, depth 6, best-of-5:

| metric | ratio (candidate/ref) |
|---|---:|
| startpos | 0.9659 |
| kiwipete | 0.8724 |
| bookexit1 | 0.9839 |
| bookexit2 | 0.9019 |
| tactical | 0.9266 |
| **TOTAL median sums** | **0.9009** |
| median of position ratios | 0.9266 |

Load 7.34→6.37; 24,993 involuntary context switches. **Recommendation:
KEEP**, subject to a quiet-window confirmation. The win is avoided
collection/allocation, not a claim that every attack scan is shorter.

### 5.2 Stack repetition path — **KEEP for allocation policy; timing neutral**

`SearchPath` stores the root and all possible plies through `MAX_PLY` in
`[u64; 102]`; quiescence returns before expanding a node at the cap. `Deref`
exposes the initialized slice to the unchanged draw test.

Stage B versus stage A, depth 6, best-of-5: TOTAL ratio **0.9702**, median
of position ratios **1.0120**, with mixed per-position directions. Load
8.50→7.14; 9,084 involuntary context switches. Identity passed.

This is consistent with the audit: the old `Vec` already reused capacity,
so only one initial allocation and occasional growth are removed.
**Recommendation: KEEP only for the explicit no-heap policy, with low
speed confidence.** The ~30-line type is a simplicity-review point; if the
project does not value that one allocation per search, reverting this hunk
is reasonable. No speed win is claimed.

### 5.3 Stable ordering without the cached-key index Vec — **KEEP, neutral**

`sort_by_cached_key` was changed to stable `sort_by_key`. Equal-scored moves
therefore retain generation order, which is required for byte-identical
search. On the installed Rust, normal legal-list sizes fit the stable
sort's stack scratch; the specific guaranteed win here is removal of the
cached-key index `Vec`, not a promise that every possible slice size never
allocates.

Sort-only ablation versus stage B, depth 6, best-of-5: TOTAL **1.0093**,
median position ratio **1.0138** (mixed directions). Load 4.46→5.86.
Identity passed. **Recommendation: KEEP** as a one-line allocation-policy
change with neutral measured speed. The final profile shows more
`move_score` self time from key recomputation, so this must not be sold as
a speed optimization.

### 5.4 Stack `MoveList` — **REVERTED (measured regression and excess machinery)**

The attempted implementation used 256 `Move`s (3 KiB) on stack, a cold
contiguous heap spill for pathological FENs, slice `Deref`, and mechanical
caller updates. It preserved identity and passed its tests, but was slow:

| ablation, depth 6 best-of-5 | TOTAL ratio | median position ratio |
|---|---:|---:|
| combined MoveList + `sort_by_key` vs stage B | 1.0988 | 1.1251 |
| `sort_by_key` alone vs stage B | 1.0093 | 1.0138 |
| MoveList with original cached sort vs stage B | **1.1402** | **1.1063** |

The last row isolates the stack-list cost from the sort change. The 3 KiB
initialization/copy cost is the likely dominant cost; an unsafe
`MaybeUninit` rewrite would add exactly the cleverness the philosophy
forbids. **The entire MoveList experiment is reverted and is not in the
final diff.** This is a published negative result, not a hidden failed
attempt.

## 6. Retained-change allocation measurements

Same instrumented seven-position depth-5 workload; instrumented identity
passed on all seven positions.

| workload | main events | final events | delta | main bytes | final bytes | delta |
|---|---:|---:|---:|---:|---:|---:|
| search d5 suite | 1,726,310 | 759,544 | **−966,766 (−56.00%)** | 223,755,230 | 202,572,031 | **−21,183,199 (−9.47%)** |
| eval, 46,553 positions | 326,136 | 326,136 | 0 | 26,291,155 | 26,291,156 | +1 byte (not interpreted) |

The large event reduction with a smaller byte reduction is expected after
reverting MoveList: many tiny attack/sort allocations disappear, while the
move-list buffers remain the largest byte consumer. Eval outputs are
byte-identical and its event count is unchanged.

## 7. Final profile — what did and did not improve

Matching five-second Kiwipete depth-8 sample. Baseline worker samples =
4,169; final = 4,200. Final load 6.14→6.11; baseline load 18.58→17.79, so
wall times and shares are not a controlled A/B.

| top frame | main | final |
|---|---:|---:|
| attack detection | `attackers_to`: 1,176 (28.21%) | `is_square_attacked`: 1,225 (29.17%) |
| `is_legal_move` | 1,041 (24.97%) | 1,051 (25.02%) |
| `make_move` | 344 (8.25%) | 421 (10.02%) |
| BasicEval + piece-square | 409 (9.81%) | 414 (9.86%) |
| `move_score` | 29 (0.70%) | 127 (3.02%) |
| `_nanov2_free` | 74 (1.78%) | 31 (0.74%) |
| `nanov2_malloc_type` | 51 (1.22%) | 6 (0.14%) |
| `_malloc_zone_malloc` | 40 (0.96%) | 6 (0.14%) |
| `RawVecInner::finish_grow` | 32 (0.77%) | 18 (0.43%) |

**Null result kept explicit:** attack detection remains the largest self
frame; its share did not fall. Most king-safety queries find no attacker
and must still inspect all rays. Early exit helps attacked cases and
removes collection/allocation, but this profile does not show a scan-share
reduction. Allocator frames are smaller, consistent with the direct
allocation counts. Sort key recomputation is visible in `move_score`.

## 8. Correctness and oracle verification

- **Bench identity:** all 7 positions at each of depths 5, 6, 7, 8:
  **28/28 position-depth pairs PASS** (56 engine searches), comparing depth
  reached, nodes, cp/mate score, and bestmove against the supplied reference.
- **Endgame oracle identity:** all 52 tracked `tools/endgame_suite.fen`
  positions at each of depths 5–8: **208/208 pairs PASS** (416 searches).
- `cargo test --release`: **139 unit + 4 UCI integration passed**, 0 failed;
  6 deep tests normally ignored.
- `cargo test --release --bin moruesec -- --ignored`: **6/6 deep perft
  oracles passed**, including startpos d5 = 4,865,609 and Kiwipete d4 full
  stats. Perft is green.
- `cargo clippy --release --all-targets -- -D warnings`: **clean**.
- `git diff --check`: **clean**.
- Eval: **46,553/46,553 scores byte-identical** to main.
- Self-play versus reference: **16 games, 0 errors**. Eight startpos games
  at d4 were all 62-ply fivefold draws. Eight d5 endgame games formed exact
  color-reversed pairs (14/14, 23/23, 37/37, 18/18 plies), scoring 1W–6D–1L
  = 50%. This is crash/legality/termination sanity only, not a strength gate.

## 9. Final best-of-5 timing A/B (depth 7)

Two independent interleaved sessions against the supplied reference.
Every run in both sessions passed identity (140 engine searches total).

| position | S1 ref s | S1 cand s | S1 ratio | S2 ref s | S2 cand s | S2 ratio |
|---|---:|---:|---:|---:|---:|---:|
| startpos | 0.368445 | 0.366878 | 0.9957 | 0.366494 | 0.365556 | 0.9974 |
| kiwipete | 3.300620 | 2.928507 | 0.8873 | 3.285675 | 2.929849 | 0.8917 |
| bookexit1 | 0.693347 | 0.668782 | 0.9646 | 0.694433 | 0.671361 | 0.9668 |
| bookexit2 | 1.494941 | 1.374143 | 0.9192 | 1.434490 | 1.357083 | 0.9460 |
| krk (short) | 0.011943 | 0.012607 | 1.0556 | 0.012572 | 0.012567 | 0.9996 |
| pawn_endgame (short) | 0.011359 | 0.012581 | 1.1076 | 0.011969 | 0.012593 | 1.0521 |
| tactical | 1.004844 | 0.940516 | 0.9360 | 0.987418 | 0.894196 | 0.9056 |
| **TOTAL median sums** | **6.885499** | **6.304013** | **0.9155** | **6.793053** | **6.243203** | **0.9191** |
| median of position ratios (non-short) | | | **0.9360** | | | **0.9460** |

Noise evidence:

| session | load before→after | wall / CPU s | involuntary context switches |
|---|---|---:|---:|
| S1 | 3.77→3.90 | 68.62 / 66.75 | 31,915 |
| S2 | 4.63→4.62 | 67.19 / 66.03 | 19,968 |

The ~8% total-time improvement reproduces across two sessions, but both
are contested. **It is a reproducible provisional win, not a clean
quiet-machine measurement or a stand-alone merge decision.**

Eval A/B over the 20× input gave ref median 1.680047 s, candidate 1.599609 s,
ratio 0.9521 (load 4.10→4.30; 10,940 involuntary switches). Since the eval
path did not change, this is **not claimed as an eval speedup**; it is
binary-layout/noise evidence only.

## 10. Final recommendation and pending gates

- **KEEP** the shared early-exit attack scan: clear allocation removal,
  exact semantics, and a promising isolated timing result.
- **KEEP, low speed confidence**, the stack `SearchPath` solely for the
  explicit allocation policy; mark it neutral and invite simplicity review.
- **KEEP** stable `sort_by_key` as a one-line index-allocation removal with
  neutral timing and exact equal-key ordering.
- **REVERTED** the stack `MoveList`: measured 14.0% total regression with
  the original sort and excessive merge surface. Do not resurrect it without
  a new measurement that addresses initialization cost.
- **Overall: KEEP as a PR candidate for the master agent's gates, not as an
  automatic merge.** The mission brief pre-registered semantics preservation,
  lean allocation targets, and measurement requirements. Canonical
  `search_mae_200ms`, `bench_nps_100ms`, SF1800/SF2500 @200 ms gates, and
  adversarial review remain **PENDING** in an exclusive window/PR review.
  Fixed-depth identity implies unchanged strength at equal depth; any
  movetime strength conversion still needs measurement.
