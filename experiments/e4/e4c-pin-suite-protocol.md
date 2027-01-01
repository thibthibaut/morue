# E4-c pin suite — measurement protocol (preserved for the NEXT pre-registered experiment)

> **Status banner (master PARK decision, see `e4c-park-decision.md`):** this
> protocol was drafted as an E4-c V1-fallback acceptance protocol. That use is
> **superseded**: E4-c is parked and no rescue is pushed under the old protocol.
> The suite (`e4c-pin-suite.fen`, `e4c-pin-suite.tsv`) and the measurement
> protocol below (sections 2–5) are preserved as **material for the NEXT
> pre-registered SEE experiment**. Section 6 (acceptance criteria) is
> **superseded** and must be freshly pre-registered with fresh targets and an
> adequately powered, paired gate. **NOT YET RUN** — no engine/cargo/match/
> screen/pookie command may be run for this protocol until the master issues a
> CPU token; the SF2500 block remains master-owned.

## 1. Purpose

Screen SEE variants on the positions where V2's quiescence pruning was caught
mis-signing, to quantify tactical-capture behavior of any future SEE
variant (pin-aware, allocation-free, or ordering-only) before any
time-control strength claim is made.

## 2. Suite (fixed; do not edit after first run of any future experiment)

- `e4c-pin-suite.fen` — 27 unique FENs, one per line, in group order A, B, C, D.
- `e4c-pin-suite.tsv` — per-case metadata (group, FEN, move, rust SEE, true
  SEE, source, note).
- Composition (all positions validator-checked by the independent reviewer's
  python-chess oracle run; raw artifacts were in `/tmp/e4c-oracle/` at draft
  time):
  - **Group A (17 FENs, 18 dangerous moves):** oracle dangerous-direction
    mis-signs — morue SEE < 0 while the brute-force legal-recapture minimax
    says > 0 (29 raw rows across 12 seeds, deduplicated to 18 unique
    move+FEN pairs on 17 FENs). All pin-involved. These are the captures V2's
    quiescence retain would prune.
  - **Group B (2 FENs):** search-level bestmove flips from the reviewer's
    72-position out-of-suite divergence sweep @d7 (V2 vs reference).
  - **Group C (6 FENs):** score-drift controls from the same sweep (bestmove
    agreed, |delta| 2–10cp @d7).
  - **Group D (2 FENs):** review-named cases — D01 discovered pin (rust SEE =
    0, true +100; NOTE: rust = 0 is *not* pruned under V2's SEE<0 threshold,
    ordering-relevant only), D02 mid-sequence-promotion control (not
    pin-related).
- Safe-direction mis-signs (SEE overvalues) were deliberately excluded at
  draft time: they waste nodes but cannot prune a win. A future experiment may
  re-pre-register their inclusion.

## 3. Binaries (for any future run)

| label | source |
|---|---|
| REF | `/Users/thibaut/ws/morue-main-ref/moruesec` (unmodified main reference) or the experiment's own reference build |
| variant | build of the experiment's branch (e.g. a future pin-aware/allocation-free SEE retry) |
| V2 (comparison) | build of commit `ff07b10` (parked E4-c V2), optional |

## 4. Measurement protocol (pre-registered draft)

For every FEN, for every binary, for every depth in {6, 7, 8}:

1. One fixed-depth search per cell: `position fen <FEN>` + `go depth <D>` over
   UCI, reading until `bestmove` (blocking driver; never fixed movetime).
   Record bestmove, score (cp or mate), nodes from the last `info depth` line.
2. Fixed-depth nodes/scores/bestmoves are deterministic and contention-immune:
   run each cell once; optionally repeat one cell to confirm determinism.
   nps/wall-time may be recorded but is flagged NOISY under sibling load and
   never used for decisions.
3. Driver template (sleep-pattern fallback): `{ printf 'uci\nisready\nposition
   fen <FEN>\ngo depth <D>\n'; sleep <T>; printf 'quit\n'; } | <binary> |
   grep -E '^info depth|bestmove'` with T generously above expected search time
   (d6: 10s, d7: 20s, d8: 40s under load). A blocking read-until-bestmove
   driver is preferred.
4. **Combination constraint:** any SEE variant combined with OPT2 must first
   revert OPT2's `sort_by_key` to `sort_by_cached_key` in `order_moves`
   (commit `97a16d1`) — see `e4c-park-decision.md`.

## 5. Metrics and flags (pre-registered draft)

Per binary vs REF, per depth:

- Bestmove agreement rate vs REF (primary metric).
- Score delta vs REF per position; flag any |delta| > 50cp (E4 guard threshold).
- Mate mismatch (one binary reports mate where REF does not, or a different
  mate distance) = automatic REJECT of that binary on this suite.
- Flip adjudication: for every bestmove flip vs REF, run REF at d9 (d10 if
  still tied) and record which move the deeper REF search prefers; a harmful
  flip = the tested binary picks the move deeper REF disfavors.

## 6. Acceptance criteria — SUPERSEDED

The draft criteria (zero mate mismatches; zero >50cp deltas; ≤1 harmful flip
@d7 of 27; variant harmful flips ≤ V2's) applied to the parked E4-c V1
fallback and are **superseded by the master PARK decision**. A future
experiment must pre-register its own acceptance criteria together with fresh
targets and an adequately powered, paired gate.

## 7. Interpretation limits

- This suite is a **tactical screen, not a strength claim**. No win-rate or
  Elo conclusion may be drawn from it.
- Strength claims come only from adequately powered, paired time-control gates
  (master-owned), e.g. the plan draft in `e4c-v2-vs-v1-ab-plan.md`.
- Results must be recorded per cell (FEN × binary × depth); negative results
  are reported as-is.
