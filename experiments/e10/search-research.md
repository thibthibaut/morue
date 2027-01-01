# E10 — Search research proposals (PROPOSAL ONLY)

**Status: NO CODE / NOT APPROVED.** This document is research output only.
No engine source is modified by this PR (docs-only). Nothing here is
approved for implementation; every proposal requires pre-registration
(BASELINE_E3 §3 pattern), an independent adversarial review, and the
master's explicit go-ahead before any code exists.

> **EXTERNAL EVIDENCE DISCLAIMER (applies to every external number in
> this document):** All external Elo / SPRT / CI figures below —
> GyatsoChess +4.97 ± 3.56, Andr0human +9.3 Elo [+0.1, +18.5], the
> Luminex removal result, and the Ethereal changelog entry — are
> **foreign-engine, author self-reported, measured at foreign time
> controls** (e.g., 8+0.08, 40+0.40, round robins), and **not
> independently confirmed**. The Andr0human confidence interval is
> reproduced **as reported**, not independently verified. They are cited
> as mechanism/existence evidence only, never as expected gains for
> morue. morue's own gates (E3 final verdicts) showed foreign-style node
> savings do not convert to strength in this eval-limited engine.

- Branch base: `origin/main@eca4137`. Engine src is byte-identical to
  `4546630` and unchanged through current `origin/main@455b641`
  (verified: `git log eca4137..origin/main -- src/` is empty), so all
  line cites below are valid against both the branch base and current
  main.
- **Post-base note (rev 3):** origin/main has moved since the branch
  base — head is now `455b641` (merge of PR #11 `loss-analysis-e8-prep`)
  on top of `8cb4091` (merge of PR #32 `scout4-rereview-nits`). PR #11
  (which contains commit `049e07a` / ANALYSIS.md) and PR #32 (which
  contains `experiments/scout4.md`) have therefore **merged to main**
  after rev 2; see §1 and §7 for the updated records status. This
  branch was not rebased (rev 3 sits on top of rev 2 `75cea8e`).
- Correctness pass performed read-only against `src/search.rs`,
  `src/uci.rs`, `src/tt.rs`. No cargo, no engine runs, no
  benchmark/match/static screens were executed for this document.
- No external code copied: all sources are mechanisms/ideas only
  (AGPL/GPL/no-license projects paraphrased, never reproduced). All
  mutation sketches are original pseudocode written against morue's own
  source.

## Revision log

- **Rev 1** (`ad6b077`): initial three proposals.
- **Rev 2** (`75cea8e`): research-eval technical corrections — uci.rs
  protocol paths corrected (depth/bare-`go` = `:360-361`; `infinite`
  `:341-342` and fail-safe `:357-359` explicitly excluded); ANALYSIS.md
  game-6 evidence marked cross-branch (PR #11, commit `049e07a`);
  unsupported E2-a contamination claim replaced with verifiable
  CORRECTIONS.md C-08/C-04 transposition citations; perf-analysis ledger
  name unified to E3-perf throughout; tt.rs cites corrected to
  `store_score` `:92-100` / `probe_score` `:103-111`; fail-soft kept
  BLOCKED with root Exact-store consistency (`:207` vs `:320-322`) and
  fail-hard clamp contamination of the clock score-drop signal added;
  recapture card gained null-subtree stale-slot/sentinel, per-path
  counter recompute discipline, depth-threshold alignment, TT depth
  semantics, indexing, and en-passant target semantics requirements;
  clock card gained the GoParams protocol-origin flag requirement, Instant
  re-clamp/overflow guard, 4096-node clock-check cadence/overshoot,
  infinite/fail-safe exclusions, and the fail-hard signal caveat.
- **Rev 3** (this commit): latest documentation review applied —
  prominent foreign-engine/self-reported/foreign-TC disclaimer added for
  all external Elo/SPRT/CI numbers (Andr0human CI as reported, not
  independently confirmed); PLAN.md:154-158 overlap added with explicit
  statement that `parse_go` ignores `winc`/`binc`
  (`src/uci.rs:330-332`) so the example 20+0.2 increment is not
  implemented; clock matches require a NEW pre-registered panel row
  because METRICS.md row 4 is movetime-200 only; post-base scout4
  no-overlap note added (PR #32, merged at `8cb4091`); E3-c relabeled
  REVERTED (EXPERIMENTS.md:515), not NO MERGE; Ethereal quote corrected
  to the exact "Allocate even more time when the score drops between
  searches" (10.58 changelog); per-source license labels and CPW status
  added with consistent URLs; section numbering fixed (proposals now in
  ranked order §3/#1, §4/#2, §5/#3); remaining perf-ledger old name
  removed from the rev-2 log entry; single-worker citation corrected to
  `run()` (`src/uci.rs:60-77`). All rev 2 technical corrections
  preserved; NO CODE / NOT APPROVED and one-CPU / jobs ≤ 2 unchanged.

---

## 0. Correctness pass record (read-only, against origin/main@eca4137; src unchanged through @455b641)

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
(see §4). The high-side-only change (return/store the true cutoff score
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
§3 sources).

### 0.3 Clock panic proposal — hard requirements

Any clock/time-management change must (a) preserve **byte-identity
under `go movetime` and `go depth` protocols** (`bench_nodes_d8`,
`search_mae_200ms`, oracle suite unchanged — any delta is a bug), and
(b) be validated **only** with exclusive clock-protocol tests
(`go wtime/btime`) in exclusive pookie windows per METRICS.md rule 2.
Standing warning from the corrections ledger: cross-run figure
**transposition** is a recorded failure mode — CORRECTIONS.md C-08 (an
@2500 narrative figure was actually the @1800 first-20 score from the
same log; evidence `pookie:h1_slowloop.log` /
`pookie:sf_baseline_elo.log`) and C-04 (the e4-a screen value 101.9
transposed into the e5-c row) — so every clock-game figure must be
verified against its source log before use. (The earlier unsupported
"E2-a contamination" narrative was removed in rev 2.)

---

## 1. Overlap filter (do-not-redo; verified against local records)

Excluded as already tried, surveyed, claimed, or deferred:

- **E3-a LMR / E3-b aspiration — final verdicts: NO MERGE both**
  (experiments.jsonl `E3-final-verdicts`). Binding finding: −54% /
  −12.5% node savings = zero strength gain at 200ms in this
  eval-limited engine; winrate is the only reportable strength metric.
- **E3-c corrhist — REVERTED per pre-registered rule** (EXPERIMENTS.md:515
  summary table: screen 102.2 vs 101.2, target −3% MISSED; noreset aux
  104.9; branch preserved). Not "NO MERGE" — the verdict is REVERT.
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
- **PLAN.md deferred items:** game-history repetition, 50-move wall edge
  cases, phantom ep hashing, null-move verification search, KING_TABLE
  endgame conversion; **and PLAN.md:154-158** — the "Deferred (discussed,
  not now)" bullet explicitly lists **increment-aware time management
  (winc/binc ignored in parse_go)**. This overlaps proposal #3's clock
  scope: proposal #3 must not implement increment handling, and
  `parse_go` currently consumes and ignores `winc`/`binc`
  (`src/uci.rs:330-332`, `saw_unknown = true`), so any example clock
  with an increment (e.g., 20+0.2) is **not implemented** by the engine.
- **E3-perf ranked perf top-10 + allocation audit** (EXPERIMENTS.md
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
- **Post-base scout4 no-overlap note (rev 3):** `experiments/scout4.md`
  (scout round 4, computer-chess.org revisited) merged post-base via
  PR #32 (`8cb4091`; origin/main head `455b641`). Reviewed for overlap:
  its findings are eval-side (e.g., blocked-doubled pawn interaction
  penalty, Myrddin changelog mining, TT-sizing FAQ caution); its only
  search-adjacent row is a coverage-table entry for Material + 50-move
  draw detection already covered by scout2 honorable mention #1 and
  `e4-research-search.md`. **No overlap with proposals #1–#3.**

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
3. **Simple lean Rust**, array board preserved; no bitboards (E3-perf:
   bitboard rewrite is a separate experiment only).
4. **AGPL ideas-only:** external projects are mechanisms and published
   parameters only; no external code is copied or translated.
5. **One-CPU / jobs ≤ 2:** all validation runs a single engine process,
   single search thread — the single-worker invariant lives in `run()`
   (`src/uci.rs:60-77`: `let mut worker: Option<Worker> = None;` at
   `:77`, invariant comment at `:74`); cargo invocations capped at
   jobs ≤ 2 (`cargo build -j 2`, `cargo test -j 2`); no concurrent
   benchmark or match processes; movetime/clock metrics only in
   exclusive pookie windows (METRICS.md rule 2).
6. **Pre-registration before implementation** (BASELINE_E3 §3 pattern):
   target metric, guard metrics, and reject criteria fixed before any
   code; independent adversarial review; master go/no-go.
7. **No cargo / engine / screens for this document.** This PR is
   docs-only.

---

## 3. Proposal #1 — Recapture (capture-chain) extensions

**Status: PROPOSED — ply indexing, caps, and qsearch interaction
UNVERIFIED pending code review (§0.2). Targets the documented
"tactical miss (horizon)" loss class — **cross-branch evidence**:
ANALYSIS.md game 6 row (ANALYSIS.md:37 and :98, "…f6 kick + …Rxh5 wins
the pawn"), originally from PR #11 branch `loss-analysis-e8-prep`,
commit `049e07a97349b920bc49348e46dd92cb0406332c` ("Add loss-driven
analysis report, game PGNs, and analysis tooling"). **Post-base update
(rev 3):** PR #11 has since merged to main (`455b641`), so this
evidence is now on main; the cross-branch provenance is retained for
the record.**

- **Sources (all external numbers foreign-engine / self-reported /
  foreign-TC / not independently confirmed — see disclaimer at top):**
  https://chessprogramming.org/Recapture_Extensions ·
  https://chessprogramming.org/Capture_Extensions ·
  https://chessprogramming.org/Extensions · measured small-engine
  evidence: GyatsoChess PR #12, **+4.97 ± 3.56 Elo SPRT** (10,552 games,
  8+0.08) — foreign engine, author self-reported, foreign TC
  https://github.com/GyatsoYT/GyatsoChess/pull/12 ·
  Andr0human/chess_engine PR #75, **+9.3 Elo [+0.1, +18.5]** (equal-value
  recaptures at PV nodes) — CI **as reported, not independently
  confirmed**; repo has NO LICENSE (all-rights-reserved)
  https://github.com/Andr0human/chess_engine/pull/75 · counter-evidence:
  Luminex PR #18 removed a recapture extension (author self-reported
  SPRT passed) https://github.com/changcheng967/Luminex/pull/18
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
- **Design requirements added in rev 2 review (all UNVERIFIED pending
  code review):**
  - **Null-subtree stale-slot / sentinel:** per-ply prev-target slots
    can hold stale values from sibling subtrees when read inside the
    null subtree (`src/search.rs:262-282` searches at `ply + 1` with
    `allow_null = false`); the design must write a sentinel (e.g., -1)
    on null entry or pass prev-target as a parameter so the null
    subtree never reads a stale slot.
  - **Per-path counter recompute discipline:** the extension counter
    must follow push/pop discipline like `path` (`src/search.rs:168`) —
    restored on every return path (`:255`, `:282`, `:310`, `:327`) or
    passed as a parameter — never left stale across sibling moves.
  - **Depth-threshold alignment:** the proposed `depth >= 2` must be
    aligned with existing depth constants — `NULL_MOVE_MIN_DEPTH = 3`
    (`src/search.rs:40`, used at `:263`) and the `depth == 0` →
    quiescence transition (`:227`); the threshold must be justified
    against these, not chosen ad hoc.
  - **TT depth semantics:** stores record `depth` (`:309`, `:322`,
    `:325`) and probes compare `entry.depth >= depth` (`:247`); the
    design must specify whether an extended search stores the original
    or the extended depth, since this changes cutoff eligibility and
    depth-preferred replacement (`src/tt.rs:76`).
  - **Indexing:** raw `ply` vs the clamped `ply_index` used for killers
    (`:287`); `MAX_PLY` boundary (`:26`).
  - **En-passant target semantics:** for an en-passant capture,
    `m.target()` is the ep destination square, not the captured pawn's
    square (the captured pawn sits behind the target; `is_en_passant`
    at `src/board/mod.rs:341`, ep capture handling in `make_move` at
    `src/board/mod.rs:415-417`) — "same target square" recapture
    detection must define ep semantics (exclude ep, or use
    captured-square semantics).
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

## 4. Proposal #2 — Fail-soft alpha-beta with exact-score TT stores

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
     window-clamp value (±INF = ±1_000_000_000, `src/search.rs:20` INF
     const) can reach a store under the new scheme —
     `tt.rs:92-100` (`store_score`) / `tt.rs:103-111` (`probe_score`)
     normalize |score| > MATE_SCORE/2 as mate, so any clamp leak would
     corrupt mate scores.
  5. **Root Exact-store consistency:** the root stores `Flag::Exact` at
     `src/search.rs:207` with `ply = 0`, while interior Exact stores
     (`:320-322`) use the node `ply`; mate normalization differs
     accordingly (`store_score(score, 0)` vs `store_score(score, ply)`,
     `tt.rs:92-100`). Root scores are full-window and change differently
     under fail-soft, so a design must keep root and interior Exact
     semantics consistent.
- **Metrics if ever unblocked:** `bench_nodes_d8` (contention-immune;
  expect ≤ main) + pre-registered score-delta tolerance vs
  main-reference (fail-soft changes cutoff-node scores by design;
  bestmove identity required on oracles) + `search_mae_200ms` /
  `search_spearman_200ms` in an exclusive window; slow-loop gates per
  METRICS.md. E3 caveat applies: bound tightening is an efficiency gain
  and may not convert at 200ms.

---

## 5. Proposal #3 — Clock panic time management (critical-position allocation)

**Status: PROPOSED — hard requirements in §0.3 (movetime/depth identity
+ exclusive clock-protocol tests only). Overlaps PLAN.md:154-158
deferred increment-aware time management — increment handling is out of
scope (§1).**

- **Sources (external numbers foreign-engine / self-reported — see
  disclaimer at top):** https://chessprogramming.org/Time_Management ·
  https://www.madchess.net/2020/12/19/madchess-3-0-beta-d143bb5-time-management/
  (author blog) · https://talkchess.com/viewtopic.php?t=76463 (public
  forum) · Ethereal releases — changelog entry (Ethereal 10.58), exact quote: **"Allocate even more time when the score drops between searches"** (author self-reported)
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
  **Increment caveat:** `parse_go` consumes and ignores `winc`/`binc`
  (`src/uci.rs:330-332`), so increment-aware allocation (e.g., a
  20+0.2 protocol) is **not implemented** — any clock example must be
  increment-free unless PLAN.md:154-158's deferred item is separately
  pre-registered.
- **Smallest code mutation (sketch):** ~20–30 lines, scalars only —
  `src/uci.rs:341-362` (time_limit selection; clock branch
  `:345-356`) computes the hard cap at `go` time; `src/search.rs:98`
  (deadline init) / `:160` (deadline field) / `:426-427` (clock check in
  `enter_node`, `:420-433`) allow a bounded mid-search deadline
  extension; `src/search.rs:111-140` (iterative-deepening loop in
  `search_with_tt`, `:88`) gains `prev_score` / `prev_best` /
  `stable_count` scalar fields on `Searcher` (`:158-168`). `go movetime`
  (`src/uci.rs:343-344`) and `go depth` / bare-`go` (`:360-361`) paths
  stay on the exact existing code path; the `infinite` path
  (`:341-342`, `time_limit = None` — client ends with `stop`) and the
  fail-safe path (`:357-359`, `FAIL_SAFE_MOVETIME_MS` = 100 ms, `:37`)
  are explicitly **excluded** from any panic extension.
- **Design requirements added in rev 2 review (clock card):**
  - **GoParams protocol-origin flag — currently NOT implementable as
    sketched:** `GoParams` (`src/uci.rs:45-48`) carries only `max_depth`
    and `time_limit`, and `Searcher` receives only
    `time_limit: Option<Duration>` (`src/search.rs:88-98`), so the
    search cannot distinguish a movetime-origin limit from a
    clock-origin limit. A protocol-origin flag must be added to
    `GoParams` and threaded through `spawn_search`
    (`src/uci.rs:183-207`) into `search_with_tt` (`src/search.rs:88`)
    before any panic extension can be gated correctly.
  - **Instant re-clamp / overflow guard:** deadline init is
    `Instant::now() + limit` (`src/search.rs:98`); a mid-search
    extension must re-clamp against the hard cap and guard `Instant`
    arithmetic overflow (`Instant + Duration` panics on overflow).
    `MAX_MOVETIME_MS` (`src/uci.rs:41`) clamps input only.
  - **4096-node clock-check cadence / overshoot:**
    `CLOCK_CHECK_NODES = 4096` (`src/search.rs:31`), checked at `:425`
    (`is_multiple_of`); deadline changes take effect only at the next
    check, so any deadline overshoots by up to 4096 nodes. An extension
    smaller than the cadence overshoot is meaningless, and the current
    overshoot behavior on movetime/depth paths must be preserved for
    the identity requirement.
  - **Infinite / fail-safe exclusions:** `infinite` (`src/uci.rs:341-342`)
    and fail-safe (`:357-359`) paths must never receive a panic
    extension (see mutation sketch above).
  - **Fail-hard signal caveat:** the score-drop panic signal compares
    iteration scores, but under fail-hard the returned scores are
    window-clamped (`src/search.rs:282`, `:310`, `:327`), so an
    iteration-to-iteration "drop" can be a clamping artifact rather
    than a real evaluation change. The signal is contaminated unless/
    until fail-soft (proposal #2, BLOCKED §4) is designed; this caveat
    must be pre-registered with any clock experiment.
- **Consistent fast validation metric:** identity guards first — under
  `go movetime` / `go depth`, `bench_nodes_d8`, `search_mae_200ms`, and
  the oracle suite must be **byte-identical** (any delta = bug). Clock
  behavior has no contention-immune fast metric, and **METRICS.md panel
  row 4 (`gate_sf1800/2500_200ms`, METRICS.md:16) is movetime-200
  only** — a clock-protocol match therefore requires a **NEW
  pre-registered panel row** (e.g., `gate_sf1800_clock_<tc>`) appended
  to `experiments/metrics.csv` with protocol tags per METRICS.md rules,
  validated only as an **exclusive-window clock-protocol match**
  (increment-free, e.g., 40/60 with no increment — see increment caveat
  above; book-exit paired self-contained A/B vs SF1800), one CPU,
  jobs ≤ 2.
- **Likely risks:** eval-limited noise (score drops may be eval error;
  panic time can burn clock chasing noise — small factor, hard cap,
  pre-registered); all timing metrics contention-sensitive (METRICS.md
  rule 2; cross-run figure transposition is a recorded failure mode —
  CORRECTIONS.md C-08/C-04, verify every figure against its source
  log); stop-path correctness (a stopped search must never benefit from
  an extended deadline — existing `stop_worker`/`join_worker` guards at
  `src/uci.rs:169-179` re-verified); `tools/match.py` drives fixed
  movetime only, so the clock protocol itself needs a test before any
  strength claim.

---

## 6. Metrics panel reference (METRICS.md)

`static_mae_dev` / `static_mae_heldout` (contention-immune) ·
`search_mae_200ms`, `search_spearman_200ms`, `search_sign_200ms`,
`search_depth_mean_200ms` (exclusive pookie window) ·
`gate_sf1800_200ms` / `gate_sf2500_200ms` (METRICS.md:16 — **movetime
200 only**; clock protocols need a NEW pre-registered row, see §5) ·
`bench_nodes_d8` (contention-immune) · `bench_nps_100ms` (contended).
Every experiment appends rows to `experiments/metrics.csv` with
protocol tags; never overwrite.

---

## 7. Sources (per-source license/status labels; CPW URLs normalized to https://chessprogramming.org/ without www)

**Chess Programming Wiki** — community wiki; per
`experiments/icca-scout.md` §1 the wiki is currently a **read-only
recovery mirror** (content intact); mechanism reference only, no code
copied:
- https://chessprogramming.org/Recapture_Extensions
- https://chessprogramming.org/Capture_Extensions
- https://chessprogramming.org/Extensions
- https://chessprogramming.org/Fail-Soft
- https://chessprogramming.org/Fail-Hard
- https://chessprogramming.org/Alpha-Beta
- https://chessprogramming.org/Transposition_Table
- https://chessprogramming.org/Time_Management

**GitHub repos/PRs** (license per `gh repo view … --json licenseInfo`,
checked rev 3; all numbers author self-reported, ideas only):
- https://github.com/GyatsoYT/GyatsoChess/pull/12 — repo license
  **GPL-3.0**; author self-reported SPRT (foreign TC 8+0.08)
- https://github.com/Andr0human/chess_engine/pull/75 — repo **NO
  LICENSE** (all-rights-reserved); CI **as reported, not independently
  confirmed**
- https://github.com/changcheng967/Luminex/pull/18 — repo license
  **GPL-3.0**; author self-reported
- https://github.com/AndyGrant/Ethereal/releases — repo license **GPL-3.0**; changelog quote (10.58): "Allocate even more time when the score drops between searches" — author self-reported

**Blogs/forums** (no code license applicable; mechanism reference
only):
- https://www.madchess.net/2020/12/19/madchess-3-0-beta-d143bb5-time-management/
  — author blog (MadChess)
- https://talkchess.com/viewtopic.php?t=76463 — public forum thread

**Local records** (read-only): `EXPERIMENTS.md` (incl. E3-perf
performance analysis, allocation audit, and the E3-c REVERT row at
:515), `experiments.jsonl` (E3-final-verdicts, E4 verdicts),
`experiments/e4/*` (research + reviews), `experiments/scout2.md`,
`experiments/scout3.md`, `experiments/scout3-cards.md`,
`experiments/icca-scout.md`, `METRICS.md`, `PLAN.md` (incl. :154-158
deferred increment-aware time management), `BASELINE_E3.md`,
`BASELINE_E4.md`, `CORRECTIONS.md` C-08/C-04 (main-merge worktree
records; evidence `pookie:h1_slowloop.log`, `pookie:sf_baseline_elo.log`,
`pookie:part3_chain.log`), and `src/{search,uci,tt}.rs` +
`src/board/mod.rs` at origin/main@eca4137 (src unchanged through
@455b641).

**Post-base records (rev 3):** `experiments/scout4.md` — merged via
PR #32 (`8cb4091`); reviewed, no overlap with proposals #1–#3 (§1) ·
ANALYSIS.md game 6 row (ANALYSIS.md:37 and :98) — originally
cross-branch PR #11 commit `049e07a97349b920bc49348e46dd92cb0406332c`,
**merged to main at `455b641`** after rev 2; provenance retained.

---

*Docs-only PR. NO CODE / NOT APPROVED. No cargo, engine, or benchmark
screens were run. No external code copied; all sketches are original
pseudocode against morue's own source. Generated by Mistral Vibe.*
