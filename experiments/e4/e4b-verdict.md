# E4-b verdict — **PARK** (master decision, binding)

- Date: 2026-12-31. Record keeper: E4-b implementer subagent.
- Candidate: E4-b history heuristic, commit `b7cbec9` on `origin/e4-b`
  (diff stat verified identical to the measured worktree diff: 319+/21−
  across `src/main.rs`, `src/search.rs`, `src/uci.rs`).
- **Line status: RETIRED.** No further engine runs, no more n=40 slow
  gates on this line. Any future retry requires a **new pre-registered
  powered/paired design** (master requirement).

## 0. Master decision (binding): **PARK — not merge-eligible**

Master decision, 2026-12-31, overriding the implementer recommendation in
§3: under the binding eval-first / strength-conversion philosophy, an
underpowered null gate is **not** a KEEP. The pre-registered
non-regression clause (rule e) passes only in the letter; there is no
positive strength-conversion evidence (SF1800 exactly even, SF2500
+1.25 pp, pooled +0.625 pp, p = .9335), and the local fixed-depth
strength-conversion work was stopped incomplete (CPU throttle). E4-b is
recorded **PARK**. No more n=40 slow gates; no engine runs on this line.
A future retry needs a new pre-registered powered/paired design.

## 1. Gate statistics (exact; `e4b-gate-stats.py` → `e4b-gate-stats.txt`)

Pookie @200ms movetime gate, main vs E4-b (numbers as reported by the main
agent). Two-proportion z-test on score rates (the pre-registered tool),
cross-checked with chi2(1) = z², Fisher exact and exact binomial on the
doubled half-point scale (approximate — they ignore within-game draw
correlation), and a Mantel-Haenszel stratified combination across levels.

| comparison | main | E4-b | diff | z (pooled) | two-sided p | p (E4-b worse) | p (E4-b better) |
|---|---|---|---|---|---|---|---|
| vs SF1800 | 21.5/40 = 53.75% | 21.5/40 = 53.75% | +0.000 pp | 0.000 | 1.0000 | 0.5000 | 0.5000 |
| vs SF2500 | 5.5/40 = 13.75% | 6.0/40 = 15.00% | +1.250 pp | +0.159 | 0.8734 | 0.5633 | 0.4367 |
| **pooled** | **27.0/80 = 33.75%** | **27.5/80 = 34.375%** | **+0.625 pp** | **+0.083** | **0.9335** | **0.5332** | **0.4668** |
| MH stratified combined (both levels) | — | — | — | +0.129 | 0.8971 | — | — |

Power context (why the null carries no information either way): at
n=40/arm the minimum detectable effect is **21.9 pp** (significance, SF1800
rate) / **15.4 pp** (SF2500 rate); pooled n=80/arm **14.7 pp**; for 80%
power 21–31 pp. The observed pooled difference is **0.08 SE**; resolving it
at 80% power would need **≈ 90,000 games/arm** (SF2500's +1.25 pp:
≈ 12,400/arm). Half-point scores imply draws, so game-level W/D/L splits
are not recoverable from the aggregates; the score-rate z-test is primary.

Pre-registered criterion (e) ("no significant regression, two-proportion
z-test, p>0.05 at both levels and pooled"): one-sided regression
p = 0.500 / 0.563 / 0.533 → passes **in the letter only** (§0).

## 2. Diff correctness re-review (read-only, commit `b7cbec9`)

Fresh pass over the full committed diff. **No correctness defects found** —
this is not the reason for PARK. Verified: update gating (bonus only on
quiet beta-cutoffs in the negamax move loop; `bonus()` re-checks quietness;
TT/null-move cutoffs and stopped searches earn nothing); band invariants
standalone (captures ≥ 1004 > killer+history ≤ 999 > history quiets ≤ 499;
TT move prioritized separately; no overflow reachable); state lifecycle
(fresh table per `search()`; caller-owned history aged once per `go`;
`Arc<Mutex<History>>` in `uci.rs` cleared on `ucinewgame`, lock order
tt→history, worker stopped first — no deadlock path); determinism (no
clock/randomness in history paths; two independent d8 bench runs
byte-identical); 5 appended unit tests, 144+4 pass, clippy clean
(independently reproduced by e4b-review). Minor accepted observations:
history quiets can outrank quiet promotions; quiescence orders but never
updates history (consistent with killers); `piece_index` couples to enum
declaration order (no persisted state); M1 band overlap with E4-c SEE
(killer+history ≤ 999 vs capture floor 956) is a combination-time condition.

## 3. Implementer recommendation (recorded for the record — **OVERRIDDEN** by §0)

The implementer recommended **KEEP**, on the grounds that every
pre-registered acceptance clause (BASELINE_E3 §3 via BASELINE_E4) was
satisfied as written: (a) tests+clippy PASS; (b) oracles unchanged PASS;
(c) measured guards no regression PASS (0 cp on all 45 bench cells;
eval.rs untouched; A4 search-MAE@200ms screen status unknown — never
reported to the implementer); (d) target met 4x over (−42.9% nodes @d8 vs
−10% required; −19.2% excluding the bookexit1 cliff); (e) gate
non-regression PASS in the letter (p = 0.500/0.563/0.533); (f) independent
review SAFE TO MERGE standalone, high confidence, M1/M2 scoped to
combination time. Rationale offered: the gate null is statistically
uninformative at this n (§1), so parking on it would be noise-driven, and
the rule was fixed pre-implementation to prevent post-hoc goalpost moving.

**Master adjudication: OVERRIDDEN → PARK (§0).** Under the binding
eval-first/strength-conversion philosophy, a pre-registered clause that
passes only in the letter while the gate is severely underpowered and no
positive strength-conversion evidence exists does not constitute a KEEP.
The implementer's clause-by-clause reading is preserved above as the
honest record of what was measured; the decision authority's reading
binds.

## 4. What would a future retry require (master requirement)

- A **new pre-registered, powered, paired design** written before any
  implementation: e.g. paired per-position score comparison (MAE@200ms
  screen with the A4 band, 2000 positions, SE ≈ 2–3 cp) and/or a movetime
  gate sized for the effect (hundreds of games/arm, colors-reversed
  book-exit pairs), with the target effect and power stated up front.
- No more n=40/arm match blocks (MDE ≈ 15–31 pp — they cannot resolve
  realistic search-heuristic effects).
- The parked code remains on `origin/e4-b` (`b7cbec9`) unmerged; the
  independent review's M1/M2 conditions would apply to any future
  combination attempt.

## 5. Prepared but never executed (record)

- Local deterministic fixed-depth A/B (candidate as engine A, d5 then d7,
  book exits + `tools/endgame_suite.fen`, jobs ≤ 2): fully scripted
  (`experiments/e4/e4b-prepared-not-executed/run_ab.sh`,
  `make_book_exits_local.py`) but **never run** — stopped by the CPU
  throttle before any engine execution. `book_exits20.fen` and
  `sample_dev.tsv` are pookie-only, so the plan used a documented
  deterministic local book-exit reconstruction plus the local endgame
  suite; no Syzygy locally, so endgames would have played out to mate or
  the MAX_PLIES cap instead of TB adjudication. These scripts are archived
  for a future retry design, not as evidence.
- Fixed-depth bench evidence that DID complete and stands: −42.9% nodes
  @d8 (target −10%), −15.4% @d7, −14.4% @d6, 0 cp score deltas on all 45
  cells, oracles unchanged, clippy clean — node-efficiency evidence only,
  no strength-conversion evidence (see `e4b-history-implementer-log.md`).
