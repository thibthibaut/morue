# V2 vs V1 @200ms head-to-head — plan draft (preserved for the NEXT pre-registered experiment)

> **Status banner (master PARK decision, see `e4c-park-decision.md`):** this
> plan was drafted as an E4-c fallback A/B. That use is **superseded**: E4-c is
> parked and no rescue is pushed under the old protocol. The plan is preserved
> as **material for the NEXT pre-registered SEE experiment**; per the master
> decision, any V1 or pin-aware/allocation-free SEE retry requires **fresh
> targets and an adequately powered, paired gate**, pre-registered before any
> run. The N and interpretation rules below are a starting draft, not an
> approved protocol. **NOT YET RUN** — no engine/cargo/match/pookie command
> until the master issues a CPU token; SF2500 remains master-owned.

## 1. Question (draft)

Does quiescence SEE<0 pruning (parked V2 @ `ff07b10`) pay at a 200ms time
control compared to ordering-only V1 (local draft `e4-c-v1` @ `547292e`)? The
SF1800 gate (V2 vs fresh main: 42.5% vs 55.0%, z = −1.12, p = 0.26 — see
`e4c-sf1800-gate-record.md`) was inconclusive and directionally negative; a
head-to-head isolates the pruning variable because V1 and V2 differ only by
the retain block. A future experiment may re-ask this question with its own
variant pair.

## 2. Binaries (draft)

- V2: build of commit `ff07b10` (branch `e4-c`).
- V1: build of branch `e4-c-v1` @ `547292e` (local only, not pushed).
- Record `git rev-parse HEAD` for both at run time. Any SEE combination must
  first revert OPT2's `sort_by_key` (commit `97a16d1`) — see
  `e4c-park-decision.md`.

## 3. Design (draft, to be re-pre-registered)

Primary block (head-to-head, startpos):

    ~/.local/bin/uv run --with python-chess tools/match.py \
        --engine <V2 binary> --opponent engine --opponent-engine <V1 binary> \
        --games 200 --movetime 200 --seed 42

- `match.py` alternates colors each game and referees with python-chess;
  results are from the `--engine` perspective.
- Draft N = 200 (100 per color); minimum acceptable N = 100. **Power note for
  the future pre-registration:** N=200 gives ~±10pp minimum detectable effect
  at 80% power; N=100 gives ~±14pp; a 12.5pp effect needs ~251 games/arm.
  The master's "adequately powered, paired gate" requirement means the future
  pre-registration should size N from an explicit power analysis and use a
  paired design (each start position played with both colors).
- Statistics (draft): single-proportion test — V2 score rate p̂ vs 50%
  (draws = ½): z = (p̂ − 0.5)/√(0.25/N), two-tailed p, 95% CI; state achieved
  power for the observed effect. No early stopping; report actual N.
- Secondary metrics (recorded, not decision metrics): depth reached @200ms,
  nodes; nps flagged NOISY under sibling load, never used for decisions.

Optional block 2 (tactical sensitivity, only if block 1 is inconclusive):
same command with `--start-fens e4c-pin-suite.fen --games-per-fen 2`
(27 FENs × 2 = 54 games, colors alternated).

## 4. Interpretation rules (draft, superseded — to be re-pre-registered)

1. Variant significantly better (p < 0.05, CI above 50%) AND pin suite clean
   (no mate mismatches, ≤1 harmful flip) → pruning pays; keep the pruning
   variant.
2. Inconclusive AND the pruning variant shows more harmful flips on the pin
   suite → prefer the ordering-only variant.
3. Inconclusive AND no suite difference → prefer the pruning variant only if
   its depth-reached @200ms advantage is confirmed; otherwise prefer the
   simpler ordering-only variant.
4. Ordering-only variant significantly better → log the pruning experiment as
   a negative result.
5. Any mate mismatch vs REF on the pin suite rejects that binary on tactical
   grounds regardless of the A/B result.

## 5. Honesty rules (carried forward)

- Report actual N, p/CI, and the power statement; no early stopping, no
  selective reporting.
- Negative and inconclusive results are reported as-is.
- V1 currently carries **no strength claim** (see `e4c-sf1800-gate-record.md`);
  any future run of this plan is the first measurement that could create one,
  in either direction.
- Do not touch the master-owned SF2500 block, pookie, or other worktrees.
