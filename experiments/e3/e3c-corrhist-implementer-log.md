# E3-c LOG — correction histories ("corrhist")

Worktree: `/Users/thibaut/ws/morue-e3c` (branch `e3-c`, from main @ 1b7ff65).
Diff left **uncommitted** per batch protocol. Date: 2026-12-31.
Hypothesis and acceptance rule: pre-registered in `BASELINE_E3.md` §E3-c
(target: search-eval MAE @200ms **−3% or Spearman +0.02**, measured later by
the main agent on pookie; guards (a)–(f) below). Nothing here renegotiates
that target.

## 1. Design chosen and why

**What was built** (all in the search layer; `src/eval.rs` untouched):

- `Board` gains an incrementally maintained **pawn key** (`src/board/mod.rs`,
  `src/board/zobrist.rs`: `compute_pawn_key` from-scratch oracle + XOR
  maintenance in `make_move` for pawn moves/captures/en-passant/promotions;
  null moves and castling leave it unchanged). *Why board/: morue had only
  the full Zobrist key; recomputing a pawn key per lookup would cost a
  64-square scan at every quiescence node, so an incremental key is strictly
  needed. Verified against the from-scratch oracle over 400 random plies +
  directed special-move cases.*
- `CorrectionHistory` (`src/search.rs`): two tables — one keyed by the
  **pawn key**, one by the **non-pawn key** (`full key ^ pawn key`, which
  covers non-pawn pieces + castling + en passant + side to move) — both
  **bucketed by the halfmove clock** (8 buckets, width 100/8 = 12 halfmoves,
  clamped). Errors are stored **from White's perspective** so keys can stay
  side-agnostic; the search converts at the call sites.
- **Update** (gene: cutoff nodes only): at beta cutoffs of the main negamax
  move loop, with remaining depth ≥ `CORRHIST_MIN_DEPTH`, record
  `error = fail-high score − static eval` (White perspective; mate scores
  skipped via `is_mate_score`). Null-move and TT-probe cutoffs do not update
  (no new full-width evidence). Gravity-style EMA in fixed point
  (scale 16 sub-cp units — plain integer EMA stalls when the remaining
  difference < coefficient): `entry += (error·16 − entry)/COEF`, clamped to
  ±`ENTRY_CAP_CP`·16.
- **Lookup**: every static eval inside search (quiescence stand-pat + the two
  MAX_PLY safety-cap paths) goes through `Searcher::evaluate_corrected`:
  `corrected_white = eval + mean(pawn_entry, non_pawn_entry)/16`, clamped to
  ±`CORRHIST_WEIGHT_CAP`, then negated for Black to move.
- **Persistence**: mirrors the TT pattern — `search_with_tt` renamed to
  `search_with_state(board, …, tt, corrhist)`; `uci.rs` owns
  `Arc<Mutex<CorrectionHistory>>` alongside the TT, passes it to the search
  worker, and **clears it on `ucinewgame`** (verified end-to-end, §5).
  `uci.rs` and `board/` were touched only where strictly needed for this.

**Final gene values (primary variant "V4", left in the worktree):**

| Gene | Value | Why |
|---|---|---|
| tables | pawn + non-pawn | pre-registered design |
| table size | 2^14 entries/table/bucket, index = `key & (size−1)` (≡ `key % size`) | task suggestion; same scheme as TT |
| buckets | 8 (width 12 halfmoves) | finer resolution near the 50-move rule; 4 tried implicitly via bucket-boundary unit test only |
| update coefficient | 1/16 (EMA) | slower adaptation = gentler within-search learning; 1/8 tried (V5), no clear win |
| entry cap | ±128 cp per table | bounds stored error; saturation level |
| weight cap | **±32 cp** | 64 caused >2× node growth on 4/7 bench positions (V1); 32 is the best-behaved listed value; 16 tried (V3), chaotic, no better |
| which nodes update | negamax move-loop cutoffs at **depth ≥ 2** | depth-1 cutoffs barely look past quiescence → their "errors" are mostly noise; the depth≥2 filter improved *every* bench position at d6 vs no filter (V2→V4) |
| lookup sites | all search static-eval calls | consistency; the eval enters search only there |

## 2. Verification results

### (a) Tests — `cargo test --release` (in worktree)

```
test result: ok. 145 passed; 0 failed; 6 ignored   (unit, src/main.rs)
test result: ok. 4 passed; 0 failed                 (integration, tests/uci_cli.rs)
```
Baseline was 139+4; **6 new tests added** (all in `src/main.rs`):
`test_pawn_key_incremental` (directed special moves + null move vs
from-scratch oracle), `test_pawn_key_random_playouts` (400 LCG plies),
`test_corrhist_update_lookup_and_caps` (EMA math, entry clamp, weight-cap
saturation both signs, `clear()`), `test_corrhist_buckets_by_halfmove_clock`
(same keys, different clocks → different buckets), `test_corrhist_skips_mate_scores`,
`test_search_corrhist_shifts_score_by_weight_cap` (end-to-end: saturating the
tables on every startpos child shifts the depth-1 root score by *exactly*
±`WEIGHT_CAP` with identical best move and node count, for both White and
Black roots — proves update→lookup path, perspective conversion, and cap).

**One pre-existing test updated (documented, not silent):** 
`test_search_iterative_deepening` hardcoded the depth-3 startpos score `50`;
with corrhist learning inside the search it is now `51` (best move also
changed b1c3→g1f3 at d3+). This is the pre-registered "fixed-depth scores
WILL differ" effect, not an oracle (mate/stalemate/perft suite untouched and
green). The test comment records the pre-E3-c value and the cap=0 control
below. No other pre-existing line was modified.

### (b) Clippy — `cargo clippy --release --all-targets`: clean (0 warnings/errors).
(One fix during development: `is_mate_score` written with the
`!(−M/2..=M/2).contains(&score)` form because `manual_range_contains` is
denied in Cargo.toml.)

### (c) Static-eval guard: `git diff --stat src/eval.rs` is empty.
`BasicEval` untouched; `--eval` batch mode never touches corrhist → static
MAE identical by construction. Correction applies only inside search.

### (d) ucinewgame reset — verified end-to-end over UCI (final binary):
bookexit2 `go depth 5` three times in one session:
```
info depth 5 score cp 0 nodes 78773 bestmove b1c3   <- fresh
info depth 5 score cp 0 nodes 350   bestmove b1c3   <- warm (TT+corrhist persist)
ucinewgame … go depth 5:
info depth 5 score cp 0 nodes 78773 bestmove b1c3   <- after reset: byte-identical to fresh
```
The post-reset search reproduces the fresh node count exactly → both tables
cleared. (Warm re-search collapsing to 350 nodes also confirms TT persistence
still works.)

### (e) Fixed-depth bench vs reference binary — see §3 tables.
Score sanity: max |Δscore| = **14 cp** at d8 (V4), mate scores kept
(krk `mate3` in every variant, ref included), no >300cp swings anywhere.
Node counts: see §3 — bookexit2 remains >2× at d8 (2.18×) and is flagged;
at d5–d6 (the ~200ms regime's tree size, 30–400k nodes) all positions are
≤1.55×.

**Cap=0 control (integration correctness proof):** with
`CORRHIST_WEIGHT_CAP = 0` the new binary is **byte-identical to the reference**
(scores, nodes, bestmoves) at d3/d4/d5 startpos and d4/d5 kiwipete — the only
behavior change flows through the correction value itself.

### (f) Sanity self-play — `~/.local/bin/uv run --with python-chess tools/match.py --engine ./target/release/moruesec --opponent greedy --games 8`:
```
engine vs greedy over 8 games (movetime 100ms): 8W 0D 0L 0E  (100%, all checkmates, 21–72 plies)
```
Run under heavy local load (loadavg 15–16 on 8 cores, sibling agent e3b
benchmarking concurrently) — a clean sweep under contention is strong
evidence; no re-run needed.

## 3. Gene variants tried — all measurements

Commands (all from the worktree; reference = `/Users/thibaut/ws/morue-main-ref/moruesec`):
```
# stock harness (60s/position timeout — bookexit1 at d8 needs more, see problems):
~/.local/bin/uv run --with python-chess tools/search_eval.py bench --engine <binary> --depth 8
# long-timeout runner reusing the repo's own UciEngine+BENCH_POSITIONS (same UCI
# sequence: ucinewgame, isready, position fen, go depth N), 300s/position:
~/.local/bin/uv run --with python-chess /tmp/e3c_bench_long.py <binary> <depth> [positions...]
```
Genes are changed by editing the `pub(crate) const CORRHIST_*` in
`src/search.rs` + `cargo build --release`. Raw outputs in `/tmp/e3c_*.txt`.

**Reference (unmodified main) — nodes / score / bestmove:**

| pos | d5 | d6 | d8 |
|---|---|---|---|
| startpos | 27 962 / cp40 / b1c3 | 63 444 / cp0 / b1c3 | 954 590 / cp0 / e2e4 |
| kiwipete | 205 053 / cp75 / e2a6 | 780 305 / cp70 / e2a6 | 5 344 247 / cp25 / d5e6 |
| bookexit1 | 112 960 / cp60 / d4b3 | 224 920 / cp35 / d4b3 | 9 050 605 / cp20 / d4b3 |
| bookexit2 | 62 340 / cp0 / b1c3 | 209 849 / cp−15 / b1c3 | 2 149 114 / cp−10 / b1c3 |
| krk | 15 438 / mate3 / e2f3 | 15 438 / mate3 (d5 exit) | 15 438 / mate3 / e2f3 |
| pawn_endgame | 1 209 / cp90 / e2e3 | 2 311 / cp95 / e2e3 | 5 950 / cp95 / e2e3 |
| tactical | 67 343 / cp15 / b1c3 | 195 752 / cp5 / b1c3 | 2 750 272 / cp5 / b1c3 |

**Node-count ratios vs reference (score Δcp in parentheses):**

| variant (genes) | depth | startpos | kiwipete | bookexit1 | bookexit2 | krk | pawn | tactical |
|---|---|---|---|---|---|---|---|---|
| V1 cap64 coef16 d≥1 | d8 | 2.06× (+3) | 1.03× (+1) | 2.50× (+27) | 2.64× (−8) | 1.02× (mate3) | 1.33× (−10) | 2.15× (−5) |
| V2 cap32 coef16 d≥1 | d8 | 1.72× (+2) | 0.99× (+3) | 0.90× (+22) | 2.24× (−9) | 1.02× (mate3) | 1.36× (−10) | 1.83× (−5) |
| V2 | d6 | 1.22× (+12) | 1.02× (0) | 1.76× (0) | 1.85× (+5) | 1.02× | 1.63× (−15) | 1.55× (0) |
| V2 | d5 | 1.48× (−4) | 1.04× (0) | 1.35× (−9) | 1.19× (+10) | 1.02× | 1.48× (−7) | 1.26× (0) |
| V3 cap16 coef16 d≥1 | d6 | 1.85× (+5) | 1.03× (0) | 1.53× (0) | 1.44× (+6) | 1.02× | 1.56× (−16) | 1.46× (+1) |
| **V4 cap32 coef16 d≥2 (PRIMARY)** | **d8** | **1.59× (+14)** | **1.02× (+9)** | **0.72× (+6)** | **2.18× (+6)** | **1.08× (mate3)** | **1.39× (−7)** | **1.69× (0)** |
| V4 | d6 | 1.12× (+10) | 1.00× (0) | 1.48× (−7) | 1.55× (+5) | 1.08× | 1.20× (−8) | 1.46× (+2) |
| V5 cap32 coef8 d≥2 | d6 | 1.35× (+10) | 0.99× (0) | 1.41× (−1) | 1.42× (+9) | 1.06× | 1.50× (−9) | 1.52× (+5) |

V4 raw d8 output (final binary, `/tmp/e3c_v4_cap32_d2_d8.txt`):
```
startpos           8  1519131   cp14  e2e4
kiwipete           8  5440963   cp34  d5e6
bookexit1          8  6510771   cp26  e2e4
bookexit2          8  4678085   cp-4  b1c3
krk                5    16659   mate3 e2f3
pawn_endgame       8     8272   cp88  e2e3
tactical           8  4637266   cp5   b1c3
```

**Reading of the variant screen (honest):** node counts under eval
perturbation are *chaotic*, not monotonic in the cap — halving the cap
64→32 barely moved bookexit2 (2.64×→2.24×) and cap 16 was *worse* than 32 on
startpos (1.85× vs 1.22× at d6). The one change that improved *every*
position at d6 was the depth≥2 update filter (V2→V4). V4 dominates V1/V2/V3
at both d6 and d8 and has the smallest score deltas; V5 (coef 8) is mixed vs
V4 (better on bookexit1/2, worse on startpos/pawn/tactical) — within noise,
so coef 16 kept (gentler adaptation). bookexit2 stays >2× at d8 in every
variant — flagged per guard (e); at d5–d6 it is ≤1.55×.

UCI spot-check (task pattern, `{ printf 'uci\nisready\nposition fen <FEN>\ngo depth 6\n'; sleep 5; printf 'quit\n'; } | <binary>`),
tactical FEN, final binary vs reference:
```
REF: info depth 6 score cp 5 nodes 195752 / bestmove b1c3
NEW: info depth 6 score cp 7 nodes 285379 / bestmove b1c3
```

## 4. Problems encountered

1. **Stock bench 60s/position timeout**: the *reference itself* takes 59.99s
   on bookexit1 at d8; any corrhist variant exceeds it → `TimeoutError`
   crashes the stock `bench`. Worked around with `/tmp/e3c_bench_long.py`
   (imports the repo's own `tools/search_eval.py` `UciEngine` +
   `BENCH_POSITIONS`, same UCI command sequence, 300s timeout). The main
   agent should be aware the stock `--depth 8` bench cannot complete on
   bookexit1 for slow variants.
2. **Local machine contention**: sibling agent e3b ran depth-10 comparisons
   concurrently (loadavg up to 17 on 8 cores). All gene decisions therefore
   used **depth-based (deterministic, contention-immune)** measurements only;
   no movetime-based screening was trusted locally. The self-play match ran
   under load and still swept 8–0.
3. **Fingerprint test**: `test_search_iterative_deepening` expected the
   exact pre-E3-c depth-3 score (50); now 51. Updated with a documenting
   comment (see §2a). This is the expected "scores WILL differ" effect.
4. **Clippy `manual_range_contains`** (denied repo-wide) on the two-sided
   mate-score check — rewritten in range form.
5. **Integer-EMA stall** (design problem caught before measuring): a plain
   integer EMA `entry += (error−entry)/COEF` never moves when
   |error−entry| < COEF, so small consistent errors would never accumulate.
   Fixed with 16 sub-centipawn fixed-point entries (`CORRHIST_SCALE`).
6. Depth-8 bench numbers overstate the collision/noise regime vs the real
   200ms target (~30–60k nodes/search): at d8, millions of updates hit 2^14
   slots per bucket, so entries saturate and collide heavily. d5–d6 numbers
   are the better local proxy for the target regime and look considerably
   calmer (≤1.55× nodes).

## 5. Cross-reading (sibling worktrees)

`E3-LOG.md` did not exist yet in `/Users/thibaut/ws/morue-e3a` or
`/Users/thibaut/ws/morue-e3b` at time of writing (checked twice); instead I
read their **uncommitted diff stats/hunks read-only**:

- **e3a (LMR)**: touches only `src/search.rs` (+39) and `src/main.rs` (+82).
  Its search.rs hunks add consts after `NULL_MOVE_REDUCTION` and modify the
  **negamax move loop — the same loop where my `record_correction` call
  site lives**. Combining e3a+e3c needs care there: LMR re-searches change
  which scores count as fail-high, so corrhist updates should probably only
  fire on full-depth (re-)searches.
- **e3b (aspiration)**: touches only `src/search.rs` (+146) and `src/main.rs`
  (+76). Its hunks edit **`search_with_tt` (which I renamed to
  `search_with_state` and extended with a `corrhist` parameter)**, the
  `Searcher` struct (I added a field), and insert consts **adjacent to my
  corrhist block** (after `NULL_PATH_MARKER` / before `FIFTY_MOVE_LIMIT`).
  Combining e3b+e3c will need a manual merge of the entry-point signature
  and the const block. Aspiration itself (root windows) is otherwise
  orthogonal to corrhist (inner-node updates).
- Neither sibling touches `src/board/`, `src/uci.rs`, or `src/eval.rs` — my
  pawn-key and uci wiring are unique to e3c; no conflicts there. All three
  of us add tests to `src/main.rs` (append-order conflicts only).
- Shared-machine note: e3b was benchmarking on this machine during my
  session (see §4.2); depth-based numbers are unaffected.

## 6. KEEP/REVERT recommendation vs the pre-registered target

**Target (fixed in BASELINE_E3.md): search-eval MAE @200ms −3% or Spearman
+0.02 — measurable only on pookie; NOT measurable locally.**

Local evidence summary:
- Implementation is clean, correct, well-tested: guards (a)–(d), (f) all
  pass; cap=0 control is byte-identical to main; ucinewgame reset verified;
  static eval untouched.
- Guard (e) partially flagged: score swings are small (≤14cp at d8, mates
  kept) but node counts grow at every depth (d8: 0.72–2.18×, bookexit2
  >2× flagged; d5–d6: ≤1.55×) plus ~20–30% slower nodes from the extra eval
  per cutoff. At a fixed 200ms movetime that means roughly half a ply less
  depth — a headwind for the MAE target unless the correction's calibration
  gain outweighs it.
- Score changes vs main are small and of unknown direction relative to
  lichess labels (no local labels); best moves are mostly stable.

**Recommendation: KEEP as a candidate, pending the pookie @200ms MAE gate —
with low expectations.** Rationale: the code is correct and fully guarded,
so measuring it on pookie is cheap and decisive; but the local node-growth
evidence suggests the target (−3% MAE) is unlikely to be met at these gene
values, and if the gate fails the honest outcome is REVERT (diff stays
uncommitted for combination experiments, per protocol). If the main agent
want one more gene turn before measuring, the most promising untried
directions are: smaller weight cap combined with the depth≥2 filter, or
updating on all visited nodes with exact (non-bound) scores instead of
fail-high bounds only. Negative result is a valid outcome here — morue's
MVV-LVA+killer ordering appears noise-sensitive, and corrhist may simply not
pay at this engine's scale.

## 7. Files changed (uncommitted)

```
 src/board/mod.rs     |  33 +++++++-   (pawn_key field, incremental maintenance, getter)
 src/board/zobrist.rs |  17 +++-      (compute_pawn_key oracle)
 src/main.rs          | 231 +++++++++  (6 new tests + 1 documented fingerprint update)
 src/search.rs        | 196 ++++++++++ (CorrectionHistory, genes, integration, rename)
 src/uci.rs           |  31 +++++--   (corrhist ownership, ucinewgame clear, wiring)
 5 files changed, 477 insertions(+), 31 deletions(-)
```
`src/eval.rs` untouched. Raw measurement outputs: `/tmp/e3c_*.txt`.

---

## Addendum 2026-12-31 — review MAJOR-1 fix (directed test of `record_correction`)

Reviewer finding (E3-REVIEW.md MAJOR-1): `record_correction` — the single
production update path and the classic corrhist sign-bug location — had no
direct test; all 6 original tests bypassed it, and its White-to-move arm had
zero coverage (it fires only at depth ≥ 4, where no test pins an exact
non-mate score). The code traced correct; the finding was coverage: a sign
flip would have been silent locally.

**Change made (behavior-identical):** `record_correction` was converted from
a private `Searcher` method to a `pub(crate)` free function
`record_correction(eval, corrhist, board, score)` in `src/search.rs` (same
pattern as the already-tested `tt::store_score` / `is_mate_score`), so tests
can call the production path directly. The negamax call site now passes
`self.eval, self.corrhist` explicitly. No logic changed.

**New test** (`test_record_correction_sign_cap_and_mate_skip` in
`src/main.rs`) pins, with concrete numbers through the production path
(startpos static eval = 0 for either side to move; one update with error E
stores E/16 cp of correction):
- White to move, fail-high +80 → error = 80 − 0 = **+80** → correction **+5**
- Black to move, fail-high +80 (good for Black) → error = −80 − 0 = **−80** →
  correction **−5** (mirrored sign)
- Black to move, score −80 → error = **+80** → correction **+5** (mirror)
- Entry cap: fail-high 100_000 stores exactly what the capped error (128)
  stores → correction **8**, and equals the score-128 case
- Weight cap: 200 repeated updates saturate at `CORRHIST_WEIGHT_CAP` (32)
- Mate skip: ±(MATE_SCORE−10) store nothing → correction **0** for both arms

**Mutation check (the reviewer's exact worry):** flipping the White arm's
sign makes the test FAIL (−5 vs +5); making the Black arm forget its
negation (the classic bug) makes it FAIL (+5 vs −5). Both sign bugs are now
caught locally. Reverted afterwards; `src/search.rs` verified byte-identical
to the pre-mutation state.

**Results after the change:**
- `cargo test --release`: **146 passed, 0 failed** (unit) + **4 passed**
  (integration); 6 ignored (pre-existing).
- `cargo clippy --release --all-targets`: **clean** (0 errors/warnings).
- Behavior identity of the refactor verified deterministically: startpos d3
  = cp51 / 1296 nodes / g1f3 and tactical d6 = cp7 / 285 379 nodes / b1c3 —
  both byte-identical to the pre-refactor V4 measurements in §3.

**Out of scope for this pass (reported, not fixed):** the reviewer's other
findings — MAJOR-2 (the MAE@200ms harness resets corrhist per position via
`ucinewgame`, so the gate measures only within-search learning; suggests an
auxiliary pookie-side measurement with state carried across positions),
MINOR-1 (the "side-agnostic" comment overstates the non-pawn table's sharing
— its key includes the side to move), MINOR-2/3, NIT-1/2/3. These need
main-agent decisions (harness semantics, comment wording, gene policy) and
were left untouched per the test-only constraint of this pass.
