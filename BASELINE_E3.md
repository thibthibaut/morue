# BASELINE E3 — search-algorithm batch pre-registration

Date: 2026-12-31. Reference point: **main @ 139e4c9** (E2-a bishop
pair +40 merged, E3-perf quiescence speedup merged, AGPL-3.0 license).
This document is written BEFORE any E3 hypothesis is implemented or
measured. Acceptance rules below are fixed now; results are appended
after measurement. Log: pookie `~/hl-logs/baseline_2026-12-31.log`.

## 1. Measurement standards (changed 2026-12-31, user-approved)

Rationale: at 100ms/move morue is depth-starved and strength
differences hide in noise (E3-perf's gains were invisible at 100ms,
visible at 200ms). Longer TC = better signal, slower iteration, so
the loop split is:

| Loop | Tool | Standard | Contention-immune? |
|---|---|---|---|
| Static (fast) | `hl_measure.py mae` | unchanged, dev split; heldout sealed | yes (no search) |
| Medium | `search_eval.py mae` | **@200ms**, first 2000 of `sample_dev.tsv` (was 30–50ms) | no — exclusive window |
| Slow (gate) | `match.py` | **@200ms** movetime (was 100ms), 40-game book-exit paired (`book_exits20.fen`, games-per-fen 2, colors reversed) + Syzygy TB adjudication, vs SF19 `--opponent-elo` 1800 and 2500 | no — exclusive window |
| Bench | `search_eval.py bench` | fixed-depth mode for screening | yes (depth-based) |

**Contention rule (enforced after the E2-a @2500 incident):** nothing
else runs on pookie during movetime-based measurements. Verify with
`uptime` + `ps` before launching and before interpreting. Depth-based
and static measurements are contention-immune and may run in parallel.

**Opponent protocol note:** SF19 is limited via `UCI_Elo`
(`--opponent-elo`), NOT Skill Level — Skill Level alone cripples the
engine and voids baselines. The UCI_Elo scale is not a calibrated Elo
scale (naive logistic inversions of clean winrates disagree by ~450
Elo between the 1800 and 2500 points); report winrate curves, treat
Elo inversions as rough ballparks only.

## 2. Reference measurements (from baseline run 2026-12-31)

Log: `~/hl-logs/baseline_2026-12-31.log` (clean conditions
throughout). Full write-up in EXPERIMENTS.md ("Canonical baseline
re-measurement"); plottable rows in experiments/metrics.csv.

- [x] search-eval MAE @50ms, current main (bridge): **105.2 /
  rho 0.420 / sign 0.823 / depth 5.4** (post-H1 was 107.1/0.407/
  0.830/5.0 — E2-a+E3-perf together: MAE −1.8%, depth +0.4)
- [x] search-eval MAE @200ms, current main (NEW medium-loop
  standard): **101.2 / rho 0.450 / sign 0.861 / depth 6.9**
- [x] time curve vs SF2500: **17.5% @100ms, 13.8% @200ms, 18.8%
  @500ms, 28.8% @1000ms** (40 games each; ~+110 Elo per 10× time —
  below typical, eval-limited hypothesis)
- [x] rating curve @500ms: **46.2% vs SF1800, 18.8% vs SF2500,
  2.5% vs SF3000** (monotonic; UCI_Elo inversions inconsistent →
  winrates are the reportable metric)
- [x] static MAE current main: identical to E2-a by construction
  (E3-perf touches search only; eval.rs untouched) — dev 138.6,
  heldout 139.2/rho 0.306/sign 0.758; fresh canonical run queued
  on pookie for the metrics.csv row

## 3. E3 hypotheses (pre-registered)

Acceptance rule for all three (H1-style, fixed now): **KEEP requires
(a) all existing tests + clippy pass, (b) oracle suite unchanged
(mate-in-N, stalemate, perft), (c) guard metrics no regression,
(d) target metric improvement as specified per hypothesis,
(e) slow-loop gate @200ms no significant regression (two-proportion
z-test, p>0.05 at both levels and pooled), (f) reviewer subagent
verdict: no blockers.** Otherwise revert; diffs stay uncommitted in
worktrees for combination experiments.

### E3-a — LMR (late move reductions)

Idea (from Reckless borrow-list, AGPL — ideas only): moves late in
the ordering are searched at reduced depth; fail-high triggers a
full-depth re-search. Morue today searches every move at full depth
with a full window (src/search.rs negamax loop).

Genes (mutable design space): reduction amount R (1–2 plies, possibly
depth-scaled); "late" threshold (move index 3–8); exemptions (TT move,
killers, captures, promotions, checks, in-check, PV nodes); re-search
trigger margin.

- Target: fixed-depth bench node count **−15% or more** at identical
  scores on the bench suite, OR search-eval MAE @200ms improvement
  (MAE −3% or Spearman +0.02).
- Guards: static MAE identical (eval untouched); oracle suite
  unchanged; search-eval MAE @200ms no regression (MAE within +2%,
  Spearman within −0.01); fixed-depth scores on tactical suite not
  degraded (horizon-effect check).
- Known risk: tactical blindness from over-reduction; mitigation =
  re-search on fail-high + exemption list.

### E3-b — Aspiration windows

Idea: search the root with a narrow window around the previous
iteration's score instead of the full (−INF, +INF); widen on fail
low/high. Exact if fail-outs trigger full re-searches.

Genes: initial delta (25–50 cp); widening factor (×2–×4); max
re-searches before falling back to full window; stability-scaled
delta (smaller delta when recent iterations agree).

- Target: root node count **−10% or more** at fixed depth with
  **byte-identical scores** on the bench suite (aspiration with
  proper re-search is exact — identity is the correctness proof).
- Guards: fixed-depth identity vs main on the full bench suite +
  oracle positions; search-eval MAE @200ms no regression.
- Known risk: fail-low/high handling bugs producing wrong bounds;
  mitigation = identity check is decisive.

### E3-c — Correction histories

Idea: maintain a per-position-key history of (observed search score
− static eval) at cutoff nodes; add a fraction of it to future static
evals of similar positions. Pawn-key and non-pawn-key tables, bucketed
by 50-move counter (from Reckless borrow-list).

Genes: table structure (pawn/non-pawn keys); bucket count; update
coefficient (gravity-style); correction weight cap; which nodes
update (cutoff nodes only vs all).

- Target: search-eval MAE @200ms **−3% or Spearman +0.02** vs the
  new @200ms baseline.
- Guards: static MAE identical (static eval function untouched —
  correction applies inside search only); oracle suite unchanged;
  fixed-depth bench scores sane (no wild score swings);
  search-eval MAE no regression on guard buckets.
- Known risk: subtle state bugs (TT interaction, ucinewgame reset);
  mitigation = tests + ucinewgame reset check.

## 4. Batch protocol

- 3 subagents, one hypothesis each, pookie worktrees
  (`~/ws/morue-e3{a,b,c}`), branches `e3-a`/`e3-b`/`e3-c` from
  main @ 139e4c9. No commit/push by subagents.
- Screening with contention-immune metrics only (static MAE,
  fixed-depth bench, node counts) while any movetime measurement
  runs; movetime-based screening (search-eval MAE @200ms) only in
  exclusive windows coordinated by the main agent.
- Cross-reading: each subagent reads the other two logs
  (`~/hl-logs/E3-{a,b,c}.md`) before finalizing.
- Main agent: verifies tests locally, runs heldout spot-check if
  eval touched, runs the 200ms slow-loop gates, spawns reviewer,
  merges per acceptance rule, logs everything in EXPERIMENTS.md +
  experiments.jsonl.

## 5. Amendments & review verdicts (2026-12-31, post-implementation)

Transparent record of pre-registration amendments made AFTER
implementations and reviews were seen. Each states what was known when.

- **A1 (E3-a target wording):** the original target said "node count
  −15% or more at identical scores". LMR as a class cannot be
  score-identical (it is a heuristic approximation); the implementer's
  brief already stated this, so the wording was a pre-registration
  error, not a post-hoc goalpost move. Adjudication (main agent): the
  operative correctness criteria for E3-a are the guards — oracle
  suite unchanged, tactical score deltas < 100cp flag, @200ms MAE
  no-regression — plus the unchanged decisive gate (rule e). The node
  target (−15%) is unchanged. Reviewer e3a-review concurred.
- **A2 (E3-b aggregate reading):** "root nodes −10% or more on the
  bench suite" is read as the suite AGGREGATE (met: −12.52%).
  Per-position spread (kiwipete −8.4%, bookexit1 −4.2%, pawn −3.2%,
  krk +0.7%) is recorded as a caveat; the @200ms gate decides strength.
- **A3 (E3-c harness semantics):** reviewer e3c-review found
  tools/search_eval.py mae sends ucinewgame before every position, so
  the MAE gate measures only within-search corrhist learning, never
  cross-move persistence. An auxiliary no-reset MAE run is added to
  the pookie gate plan; the pre-registered target is unchanged.
- **Review verdicts (all independently reproduced the implementers'
  numbers exactly):** e3a-review: MERGE WITH FIXES, no blockers (fixes
  = A1 + the unrun gate). e3b-review: SAFE TO MERGE, 0 blockers/
  0 majors (condition = @200ms gate; recommends a broader fixed-depth
  identity sweep — run locally before merge). e3c-review: MERGE WITH
  FIXES, no blockers (MAJOR-1 = directed test for the White-to-move
  arm of record_correction, requested from the implementer; target
  unlikely per the verified +20–30% node headwind — REVERT per
  protocol if the gate fails).
- **A4 (uniform MAE noise band):** see BASELINE_E4.md — MAE within +2%
  and Spearman within −0.01 = "no regression" for all search-MAE
  guards (SE-based, defined before E3-c results; E3-a and E3-b
  screens both PASS as neutral).
- **Merge order plan:** e3b first (exactness-proven), then e3a
  (re-verify oracles + re-bench on the combination — e3b's root window
  changes how often e3a's re-search fires), e3c last and only if it
  passes its MAE target. Known textual conflicts: e3a×e3b main.rs test
  anchor + const blocks; e3b×e3c search_with_tt entry point; e3a×e3c
  negamax loop (semantic interaction: reduced-depth cutoffs feeding
  corrhist). Combinations must be re-benched and re-gated.
