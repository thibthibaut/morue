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
