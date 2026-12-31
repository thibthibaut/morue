# BASELINE E4 — search-algorithm exploration batch (pre-registration)

Date: 2026-12-31. Reference: main @ 88caf61 (pre-E3-merge; E3
branches e3-a/b/c are pending pookie gates — E4 branches from main
and combinations are handled at merge time, re-benched). Written
BEFORE any E4 implementation. Acceptance rule: same as BASELINE_E3.md
§3 (tests+clippy, oracle suite unchanged, guard metrics no
regression, pre-registered target improvement, @200ms pookie gate
no significant regression, reviewer verdict no blockers). Canonical
metric panel: METRICS.md; rows appended to experiments/metrics.csv.

Contention rules: subagents work LOCAL ONLY (fixed-depth metrics are
contention-immune; nps/movetime numbers are NOT trusted while
siblings run). Pookie measurements (MAE@200ms screens, gates) are
run by the main agent in exclusive windows. No commit/push by
subagents; logs archived to experiments/e4/.

## E4-a — PVS (principal variation search)

Idea: in negamax, search the first move with the full window;
search remaining moves with a null (scout) window (alpha, alpha+1);
on fail-high, re-search with the full window. Exactness-preserving
with correct re-search. Pairs with E3-b aspiration (both touch
windows — merge order matters, combinations re-benched).

Genes: which moves get the full window (first only vs first +
TT/killers); re-search window (full vs widened); PV-node detection.

- Target: fixed-depth bench nodes **−10% or more @d8** with
  **byte-identical scores+bestmoves** vs reference (identity sweep
  d6-d8 on bench + oracles, like E3-b).
- Guards: oracle suite unchanged; eval.rs untouched; stop-path
  correctness (a stopped scout search must never be used).

## E4-b — History heuristic (quiet move ordering)

Idea: butterfly history tables [piece][to_square] (optionally
[from][to]), updated with a gravity-style bonus when a quiet move
causes a beta cutoff; quiets ordered by history score instead of
static piece ranks. From the Reckless borrow-list (ideas only).

Genes: table dimensions (piece-to vs from-to); bonus magnitude;
gravity/aging (divide all entries periodically); max history cap;
whether killers still get priority over history.

- Target: fixed-depth bench nodes **−10% or more @d8** vs reference.
- Guards: oracle suite unchanged; eval.rs untouched; score deltas
  flagged if >50cp on any bench position (TT interactions can shift
  scores slightly — ordering is not score-exact with a TT);
  history table reset on ucinewgame (state hygiene, like corrhist).

## E4-c — SEE (static exchange evaluation) for captures

Idea: compute the static exchange evaluation of captures (swap
algorithm on the array board) and order captures by SEE value
instead of pure MVV-LVA; variant gene: prune captures with SEE < 0
in quiescence (heuristic — flag all score deltas).

Genes: SEE ordering only vs SEE + quiescence pruning; pruning
threshold (SEE < 0 vs SEE <= 0); whether SEE applies in the main
search ordering too.

- Target: fixed-depth bench nodes **−10% or more @d8** vs reference
  (quiescence is ~92% of nodes per PERF-1 analysis — capture
  ordering/pruning there is the lever).
- Guards: oracle suite unchanged (SEE pruning can miss tactics —
  any oracle failure rejects the pruning variant); eval.rs
  untouched; score deltas flagged if >50cp; perft unaffected
  (movegen untouched).

## Amendment A4 (2026-12-31, logged in BASELINE_E3.md §5 by reference)

Uniform noise band for search-MAE guards, defined from standard
errors BEFORE seeing E3-c results and applied to all experiments
alike: MAE over the 2000-position screen has SE ≈ 2–3cp, so
"no regression" means **MAE within +2% and Spearman within −0.01**
of the reference (the same band E3-a's guard was pre-registered
with). E3-a screen: 101.0 vs 101.2 (−0.2%), rho 0.449 vs 0.450 →
PASS (neutral). E3-b screen: 102.2 vs 101.2 (+1.0%), rho 0.446 vs
0.450 → PASS (neutral, within band). The decisive strength criterion
remains the @200ms slow-loop gate (rule e) for every candidate.

## Amendment A5 (2026-12-31, transparent process log)

E4-d (futility pruning, maverick explorer) and E4-e (make/unmake
optimizer) were spawned AFTER this document was written, as part of
the user-approved "more subagents, more creativity" expansion. Their
acceptance criteria were defined in their spawn briefs and logs
rather than here — a process deviation, logged honestly:
- E4-d target (from brief): node reduction with zero score drift on
  the bench suite + oracles unchanged; reviewer e4d-review found the
  margin gene was selected post-hoc on the validation set (F3) and a
  draw-trap bug (F1, reproduced with a concrete FEN; fix verified at
  +0.002% nodes). Merge candidate pending the fix + held-out
  validation + pookie gate.
- E4-e target (from brief): fixed-depth time reduction with
  byte-identical nodes/scores (semantics preservation as the
  correctness proof); reviewer e4e-review: SAFE TO MERGE, reproduced
  −27% time and 350M-node perft identity old-vs-new. Pookie must
  confirm the timing magnitude (local timing was noise-flagged).
