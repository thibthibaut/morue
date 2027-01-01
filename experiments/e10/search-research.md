# E10 — Search research proposals (PROPOSAL ONLY)

**Status: NO CODE / NOT APPROVED.** This document is research output only.
No engine source is modified by this PR (docs-only). Nothing here is
approved for implementation; every proposal requires pre-registration
(BASELINE_E3 §3 pattern), an independent adversarial review, and the
master's explicit go-ahead before any code exists.

- Branch base: `origin/main@eca4137`. Engine src at this base is
  byte-identical to `4546630` (verified: `git log 4546630..origin/main
  -- src/` is empty), so all line cites below are valid against current
  main.
- Correctness pass performed read-only against `src/search.rs`,
  `src/uci.rs`, `src/tt.rs` at this base. No cargo, no engine runs, no
  benchmark/match/static screens were executed for this document.
- No external code copied: all sources are mechanisms/ideas only
  (AGPL/GPL/no-license projects paraphrased, never reproduced). All
  mutation sketches are original pseudocode written against morue's own
  source.

---

## 0. Correctness pass record (read-only, against origin/main@eca4137)

### 0.1 Fail-soft / fail-hard terminology — CORRECTED

An earlier draft of proposal #2 claimed morue's low side was "already
fail-soft (returns alpha, the best score found)". **That claim was
wrong.** Re-verification against the actual code:

- **High side is fail-hard.** On a beta cutoff morue returns the window
  clamp `beta` and stores `beta` as the Lower bound:
  - null-move cutoff: `src/search.rs:281-282` (`return beta`)
  - move-loop cutoff: `src/search.rs:302-310` (store `beta` as
    `Flag::Lower` at :309, `return beta` at :310)
  - quiescence: `src/search.rs:365`, `:370`, `:407-408` (`return beta`)
- **Low side is also fail-hard.** The final return is `alpha`
  (`src/search.rs:327`). `alpha` never falls below `alpha_orig`
  (`src/search.rs:243`): it rises only via the TT probe
  (`:251`, `Flag::Lower => alpha = alpha.max(score)`) or a move score
  (`:312`, `if score > alpha`). On a true fail-low (no move beats
  alpha_orig, no TT raise) morue returns **alpha_orig — the window
  clamp — not the best score found**, and stores that clamped value as
  `Flag::Upper` (`:323-325`). Returning alpha on fail-low is fail-hard
  clamping, not fail-soft. A fail-soft low side would track the best
  score found separately (initialized below alpha_orig) and return/store
  that value, which can lie below alpha_orig.
- **TT probe early return:** `:253-255` returns the probe-adjusted score
  directly when `alpha >= beta` after flag handling (`:250-252`) — a
  bound value propagated to the parent as if it were a score.
- **Exact-store policy:** `:320-322` stores `alpha` as `Flag::Exact`
  whenever any move raised alpha; the Upper store (`:323-325`) is
  skipped when the TT probe alone raised alpha (documented at
  `:317-319`).

**Consequence:** proposal #2 is reclassified **BLOCKED pending design**
(see §3). The high-side-only change (return/store the true cutoff score
instead of `beta`) is sound in principle, but a full fail-soft
conversion touches the low side, the TT-probe early return, and the
Exact/Upper store policy simultaneously, and must not be specified
without a design review.

### 0.2 Recapture extension — verification status

Ply indexing (which ply slot holds the parent move's target square; raw
`ply` vs the clamped `ply_index` used for killers at `src/search.rs:287`;
the `MAX_PLY = 100` boundary at `:26`), extension caps/counter design,
and the quiescence interaction are **UNVERIFIED — pending code review**.
Known facts from inspection: `quiescence` (`src/search.rs:333`) takes no
depth parameter, so a depth extension cannot apply inside qsearch; the
null-move subtree (`:262-282`) must be excluded; any extension must keep
`ply < MAX_PLY`. Whether a depth≥1-only extension adds anything given
qsearch already resolves captures at depth 0 is exactly the open
question code review must answer (cf. the Luminex negative result,
§4 sources).

### 0.3 Clock panic proposal — hard requirements

Any clock/time-management change must (a) preserve **byte-identity
under `go movetime` and `go depth` protocols** (`bench_nodes_d8`,
`search_mae_200ms`, oracle suite unchanged — any delta is a bug), and
(b) be validated **only** with exclusive clock-protocol tests
(`go wtime/btime`) in exclusive pookie windows per METRICS.md rule 2.
The E2-a @2500 gate-contamination incident (EXPERIMENTS.md, measurement
hygiene section) is the standing warning for clock-game measurements.

---

## 1. Overlap filter (do-not-redo; verified against local records)

Excluded as already tried, surveyed, or claimed:

- **E3 (final verdicts, NO MERGE both):** LMR (E3-a), aspiration (E3-b);
  corrhist (E3-c). Binding finding: −54% / −12.5% node savings = zero
  strength gain at 200ms in this eval-limited engine; winrate is the
  only reportable strength metric.
- **E4 (reviews on file in `experiments/e4/`):** PVS (E4-a), history
  heuristic (E4-b), SEE ordering + qsearch SEE<0 pruning (E4-c),
  futility + LMP rig (E4-d), make/unmake (E4-e).
- **`experiments/e4/e4-research-search.md` survey set:** razoring,
  verified null-move, singular extensions, multi-cut, IID, mate
  distance pruning, countermove heuristic, countermove/continuation
  history, enhanced reductions, check extensions / qsearch quiet
  checks, TT replacement schemes, LMP, futility.
- **Reckless borrow-list items** (per `experiments/icca-scout.md` §2):
  staged movepicker, score smoothing, draw randomization, GHI.
- **ICCA scout #10 pawn-ending search pack:** Rebel transition
  extension, null-move-off in pawn endings, TT emphasis in pawn
  endings, null-move test positions.
- **PLAN.md deferred:** game-history repetition, 50-move wall edge
  cases, phantom ep hashing, null-move verification search, KING_TABLE
  endgame conversion.
- **PERF-1 ranked perf top-10 + allocation audit** (EXPERIMENTS.md
  performance-analysis section and `allocation_audit` metrics row;
  opt-2 / PR #10 directive): quiescence reorder + captures-only gen
  (done, E3-perf merged), stack-allocated move lists, cheaper legality
  check, negamax reorder, king-square cache, eval scan fusion, TT_SIZE
  increase, Move 12B→4B, ray-walk wrap checks. **No movegen/allocation
  proposals are made here.**
- **E6/E7 and all scout eval ideas** (`scout2.md`, `scout3.md`,
  `scout3-cards.md`, `icca-scout.md`): KPK bitbase, Texel tuning,
  KQKP/KBNK/fortress recognizers, eval combos, and every eval term
  surveyed there.

The three proposals below are outside all of the above.

---

## 2. Constraints (binding for any future implementation)

1. **Zero dependencies.** No crates; std only.
2. **Zero/ minimal dynamic allocation in hot paths** (allocation audit
   directive, EXPERIMENTS.md `allocation_audit` row; opt-2/PR #10).
   All sketches below use scalars or fixed stack arrays only (the
   `killers: [[Option<Move>; 2]; MAX_PLY]` pattern at
   `src/search.rs:166` is the model). Note `path: Vec<u64>`
   (`src/search.rs:168`) is a known audited exception, not a model.
3. **Simple lean Rust**, array board preserved; no bitboards (PERF-1:
   bitboard rewrite is a separate experiment only).
4. **AGPL ideas-only:** external projects are mechanisms and published
   parameters only; no external code is copied or translated.
5. **One-CPU / jobs ≤ 2:** all validation runs a single engine process,
   single search thread (morue is single-worker by design,
   `src/uci.rs:183-207`); cargo invocations capped at jobs ≤ 2
   (`cargo build -j 2`, `cargo test -j 2`); no concurrent benchmark or
   match processes; movetime/clock metrics only in exclusive pookie
   windows (METRICS.md rule 2).
6. **Pre-registration before implementation** (BASELINE_E3 §3 pattern):
   target metric, guard metrics, and reject criteria fixed before any
   code; independent adversarial review; master go/no-go.
7. **No cargo / engine / screens for this document.** This PR is
   docs-only.

---

## 3. Proposal #2 — Fail-soft alpha-beta with exact-score TT stores

**Status: BLOCKED pending design** (terminology corrected in §0.1; do
not implement from this document).

- **Sources:** https://chessprogramming.org/Fail-Soft ·
  https://chessprogramming.org/Fail-Hard ·
  https://chessprogramming.org/Alpha-Beta ·
  https://chessprogramming.org/Transposition_Table
- **Intended mechanism (unapproved):** return/store the true cutoff
  score instead of the window clamp `beta`, so TT Lower entries become
  tighter lower bounds and PV scores become exact rather than clamped —
  more informative bounds, more stable scores across iterative
  deepening (`search_mae/spearman_200ms` stability).
- **Why blocked — open design questions (all cited to current code):**
  1. **Low side:** fail-soft requires a separate best-score-found
     tracker (initialized below `alpha_orig`, `src/search.rs:243`);
     today `:327` returns `alpha` (≥ alpha_orig always) and `:323-325`
     stores that clamped value as Upper. The replacement value and its
     validity as an upper bound (given children may themselves return
     bounds) must be designed.
  2. **TT-probe interaction:** `:251` raises alpha from Lower entries
     and `:253-255` early-returns the probe score when `alpha >= beta`;
     under fail-soft these bound-values propagate to parents as scores.
     The Exact-store policy at `:320-322` must be re-derived: when is a
     stored value truly exact given probe-derived returns?
  3. **Mixed scheme:** changing only the high side (`:282`, `:309-310`)
     while keeping the fail-hard low side is a non-standard mixed
     scheme; its TT flag semantics need design review before any code.
  4. **Mate band:** fail-soft returns can exceed beta; verify no
     window-clamp value (±INF = ±1_000_000_000, `src/search.rs` INF
     const) can reach a store under the new scheme — `tt.rs:92-108`
     (`store_score`/`probe_score`) normalizes |score| > MATE_SCORE/2 as
     mate, so any clamp leak would corrupt mate scores.
- **Metrics if ever unblocked:** `bench_nodes_d8` (contention-immune;
  expect ≤ main) + pre-registered score-delta tolerance vs
  main-reference (fail-soft changes cutoff-node scores by design;
  bestmove identity required on oracles) + `search_mae_200ms` /
  `search_spearman_200ms` in an exclusive window; slow-loop gates per
  METRICS.md. E3 caveat applies: bound tightening is an efficiency gain
  and may not convert at 200ms.

---

## 4. Proposal #1 — Recapture (capture-chain) extensions

**Status: PROPOSED — ply indexing, caps, and qsearch interaction
UNVERIFIED pending code review (§0.2). Targets the documented
"tactical miss (horizon)" loss class (ANALYSIS.md game 6).**

- **Sources:** https://chessprogramming.org/Recapture_Extensions ·
  https://www.chessprogramming.org/Capture_Extensions ·
  https://chessprogramming.org/Extensions · measured small-engine
  evidence: GyatsoChess PR #12, +4.97 ± 3.56 Elo SPRT (10,552 games,
  8+0.08) https://github.com/GyatsoYT/GyatsoChess/pull/12 ·
  Andr0human/chess_engine PR #75, +9.3 Elo [+0.1, +18.5] (equal-value
  recaptures at PV nodes)
  https://github.com/Andr0human/chess_engine/pull/75 · counter-evidence:
  Luminex PR #18 removed a recapture extension (SPRT passed)
  https://github.com/changcheng967/Luminex/pull/18
- **Expected mechanism:** when a capture lands on the same target square
  as the immediately preceding move (a near-forced recapture), search it
  one ply deeper so capture chains are resolved past the horizon instead
  of being statically evaluated at the leaf. morue's qsearch
  (`src/search.rs:333`) already resolves captures at depth 0, so the
  extension only matters at depth ≥ 1 nodes — the horizon region of the
  documented game-6 miss. Changes search conclusions, not node count.
- **Smallest code mutation (sketch, UNVERIFIED):** `src/search.rs` only,
  zero allocation — track the previous move's target square in a fixed
  `[i32; MAX_PLY]` array in `Searcher` (struct at `:158-168`, modeled on
  `killers` at `:166`), written per node in the move loop (`:294-316`)
  and read at the child; extend when
  `board.is_capture(&m) && m.target() == prev_target[ply] && depth >= 2
  && ply < MAX_PLY - 1` (`:26` cap guard), child searched at `depth`
  instead of `depth - 1`; per-path extension counter capped at 1–2;
  root call site (`:187-207`) initializes the slot. ~10–15 lines.
  Alternative: pass prev-target as a `negamax` parameter (`:214-222`).
- **Consistent fast validation metric:** contention-immune fixed-depth
  **tactical EPD solve-rate** (WAC-style subset at d6/d8; bestmove must
  match solution — should rise) + oracle suite unchanged +
  `bench_nodes_d8` as a **pre-registered cost guard** (extensions add
  nodes by design; cap e.g. ≤ +15–20% @d8) + `search_mae_200ms` on a
  tactical bucket in an exclusive window; slow loop =
  `gate_sf1800/2500_200ms`.
- **Likely risks:** tree growth in capture-heavy positions (mitigate:
  PV-only / equal-value / counter cap / fractional plies); the Luminex
  negative result (qsearch may already resolve the chain — gate on
  depth ≥ 2–3); must not extend inside the null subtree (`:262-282`)
  or past `MAX_PLY`; score identity vs main-reference changes on
  tactical positions by design (guards must be solve-rate-based, not
  byte-identity); E3 caveat — fixed-depth tactical gains may not
  convert at 200ms in an eval-limited engine; pre-register small bars.

---

## 5. Proposal #3 — Clock panic time management (critical-position allocation)

**Status: PROPOSED — hard requirements in §0.3 (movetime/depth identity
+ exclusive clock-protocol tests only).**

- **Sources:** https://chessprogramming.org/Time_Management ·
  https://www.madchess.net/2020/12/19/madchess-3-0-beta-d143bb5-time-management/
  · https://talkchess.com/viewtopic.php?t=76463 · Ethereal releases
  ("more time allocated when the score drops between searches")
  https://github.com/AndyGrant/Ethereal/releases
- **Expected mechanism:** morue's clock allocation is a flat
  `clamp(ms) / 20` (`src/uci.rs:353`, clock branch `:345-356` of
  `parse_go` at `:306`). Add (a) a panic factor — score drop vs the
  previous completed iteration, or best-move change between iterations,
  extends the mid-search deadline (capped by a hard limit fixed at `go`
  time); (b) savings — single legal root move, or best move + score
  stable across ≥ 2 iterations → search less. Spends saved clock where
  blunders happen; the one search lever that can convert at real time
  controls even when fixed-depth node savings don't (E3 finding).
- **Smallest code mutation (sketch):** ~20–30 lines, scalars only —
  `src/uci.rs:341-360` (time_limit selection; clock branch
  `:345-356`) computes the hard cap at `go` time; `src/search.rs:98`
  (deadline init) / `:160` (deadline field) / `:426-427` (clock check in
  `enter_node`, `:420-433`) allow a bounded mid-search deadline
  extension; `src/search.rs:111-140` (iterative-deepening loop in
  `search_with_tt`, `:88`) gains `prev_score` / `prev_best` /
  `stable_count` scalar fields on `Searcher` (`:158-168`). `go movetime`
  and `go depth` paths (`src/uci.rs:343-344`, `:358-359`) stay on the
  exact existing code path.
- **Consistent fast validation metric:** identity guards first — under
  `go movetime` / `go depth`, `bench_nodes_d8`, `search_mae_200ms`, and
  the oracle suite must be **byte-identical** (any delta = bug). Clock
  behavior has no contention-immune fast metric: validation is a
  pre-registered **exclusive-window clock-protocol match** only (e.g.,
  40/60 or 20+0.2, book-exit paired self-contained A/B vs SF1800 per
  METRICS.md panel row 4), one CPU, jobs ≤ 2.
- **Likely risks:** eval-limited noise (score drops may be eval error;
  panic time can burn clock chasing noise — small factor, hard cap,
  pre-registered); all timing metrics contention-sensitive (METRICS.md
  rule 2; E2-a @2500 contamination incident); stop-path correctness (a
  stopped search must never benefit from an extended deadline —
  existing `stop_worker`/`join_worker` guards at `src/uci.rs:169-179`
  re-verified); `tools/match.py` drives fixed movetime only, so the
  clock protocol itself needs a test before any strength claim.

---

## 6. Metrics panel reference (METRICS.md)

`static_mae_dev` / `static_mae_heldout` (contention-immune) ·
`search_mae_200ms`, `search_spearman_200ms`, `search_sign_200ms`,
`search_depth_mean_200ms` (exclusive pookie window) ·
`gate_sf1800_200ms` / `gate_sf2500_200ms` (40-game book-exit paired +
Syzygy adjudication, self-contained A/B; winrate is the reportable
strength metric) · `bench_nodes_d8` (contention-immune) ·
`bench_nps_100ms` (contended). Every experiment appends rows to
`experiments/metrics.csv` with protocol tags; never overwrite.

---

## 7. Sources

- https://chessprogramming.org/Recapture_Extensions
- https://www.chessprogramming.org/Capture_Extensions
- https://chessprogramming.org/Extensions
- https://chessprogramming.org/Fail-Soft
- https://chessprogramming.org/Fail-Hard
- https://chessprogramming.org/Alpha-Beta
- https://chessprogramming.org/Transposition_Table
- https://chessprogramming.org/Time_Management
- https://www.madchess.net/2020/12/19/madchess-3-0-beta-d143bb5-time-management/
- https://talkchess.com/viewtopic.php?t=76463
- https://github.com/AndyGrant/Ethereal/releases
- https://github.com/GyatsoYT/GyatsoChess/pull/12
- https://github.com/Andr0human/chess_engine/pull/75
- https://github.com/changcheng967/Luminex/pull/18

Local records used for the overlap filter (read-only): `EXPERIMENTS.md`
(incl. PERF-1 performance analysis and allocation audit),
`experiments.jsonl` (E3-final-verdicts, E4 verdicts),
`experiments/e4/*` (research + reviews), `experiments/scout2.md`,
`experiments/scout3.md`, `experiments/scout3-cards.md`,
`experiments/icca-scout.md`, `METRICS.md`, `PLAN.md`, `BASELINE_E3.md`,
`BASELINE_E4.md`, and `src/{search,uci,tt}.rs` at origin/main@eca4137.

---

*Docs-only PR. NO CODE / NOT APPROVED. No cargo, engine, or benchmark
screens were run. No external code copied; all sketches are original
pseudocode against morue's own source. Generated by Mistral Vibe.*
