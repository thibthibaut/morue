# E4-c PARK decision (master record)

- Date: 2027-01-01. Decided by: master (repo owner). Record drafted by the E4-c
  subagent from the master's decision message, for publication as a docs PR.
- Scope: docs only. No code is included in this record; no engine runs were
  performed to produce it.

## Decision

**PARK E4-c** (branch `e4-c` @ `ff07b10`, "SEE capture ordering + quiescence
pruning of SEE<0 captures") **as pre-registered**. Do **not** push the local
V1 draft branch `e4-c-v1` (@ `547292e`) as a rescue under the old E4-c
protocol.

## Reasoning

1. **V2 has a negative SF1800 @200ms point estimate.** Gate vs fresh main:
   17.0/40 = 42.5% vs 22.0/40 = 55.0% (−12.5pp). Two-proportion z = −1.118,
   two-tailed p = 0.263 (one-tailed p = 0.132), 95% CI [−34.2pp, +9.2pp] —
   statistically inconclusive (n=40/arm, ~31pp minimum detectable effect) but
   directionally negative. Full statistics: `e4c-sf1800-gate-record.md`.
2. **V2 has a verified pin-blind pruning channel.** The independent review's
   17,100-case differential oracle (vs a python-chess legal-recapture minimax)
   found 29/17,100 (0.17%) dangerous-direction SEE mis-signs (morue SEE < 0
   while the true exchange value > 0), all pin-involved (pre-existing or
   discovered-by-the-capture pins); a 72-position out-of-suite sweep @d7 found
   2 bestmove flips, both to moves deeper search disfavors, ≤ +10cp optimism.
   V2's quiescence `retain` can therefore prune actually-winning captures.
   Evidence: `e4c-see-review.md` (this directory).
3. **V1 (ordering only) misses the pre-registered target and has no strength
   claim.** V1 fixed-depth bench: −6.6% nodes @d8 vs the pre-registered −10%
   target (kiwipete +4.8% worse), score-exact (0cp, identical bestmoves on all
   21 bench cells); no time-control measurement of V1 exists.

## Consequence for any retry

Any V1 retry, or any pin-aware / allocation-free SEE retry, is a **NEW
pre-registered experiment with fresh targets and an adequately powered, paired
gate** — not a continuation or rescue under the E4-c protocol. The pin suite,
its measurement protocol, and the V2-vs-V1 @200ms A/B plan preserved in this
directory (`e4c-pin-suite.fen`, `e4c-pin-suite.tsv`,
`e4c-pin-suite-protocol.md`, `e4c-v2-vs-v1-ab-plan.md`) are **material for that
new pre-registration**: their acceptance criteria and interpretation rules are
superseded and must be freshly pre-registered (fresh targets; adequately
powered — e.g. ~251 games/arm for a 12.5pp effect at 80% power — and paired:
each start position played with both colors / head-to-head paired design).

## Combination constraint (recorded for any future SEE merge)

**OPT2's `sort_by_key` must be reverted in any SEE combination.** OPT2 commit
`97a16d1` ("OPT2: reduce hot-path allocations") replaced
`moves.sort_by_cached_key(|m| -move_score(...))` with
`moves.sort_by_key(|m| -move_score(...))` in `order_moves` (src/search.rs),
commenting that this avoids `sort_by_cached_key`'s temporary index Vec while
"keeping search results identical". That claim holds for ordering *semantics*
(stable sort, same keys) but not for *cost*: `sort_by_key` may evaluate the key
function O(n log n) times per sort, whereas `sort_by_cached_key` evaluates it
exactly once per element. With SEE's expensive key (64-square scratch-array
copy plus a Vec-allocating attack scan per exchange ply, called from
`move_score`), `sort_by_key` multiplies per-node SEE cost and would confound
any SEE node-count/nps measurement. Any branch combining SEE with OPT2 must
revert this hunk to `sort_by_cached_key` first.

## State at park time

- `e4-c` @ `ff07b10`: parked locally; not pushed as a candidate.
- `e4-c-v1` @ `547292e` (V1 ordering-only draft + these docs): exists locally
  at `/Users/thibaut/ws/morue-e4c-v1`; **not pushed**.
- SF2500 @200ms block: master-owned, queued; out of scope for subagents.
- Implementer log and independent review (already archived in this directory):
  `e4c-see-implementer-log.md`, `e4c-see-review.md`. Local untracked copies:
  `/Users/thibaut/ws/morue-e4c/E4-LOG.md`, `/Users/thibaut/ws/morue-e4c/E4-REVIEW.md`.

## Addendum (part 3 — SF2500 @200ms completed, 2027-01-01)

SF2500 @200ms: **V2 9.5/40 = 23.75% vs main 5.0/40 = 12.5% (+11.25pp)**;
z = +1.306, two-tailed p = 0.192, 95% CI [−5.5pp, +28.0pp]. Stratified
combined analysis across both levels is null (Cochran–Mantel–Haenszel-style
z = −0.06, p = 0.95; inverse-variance combined +2.4pp ± 6.8pp, p = 0.73;
interaction p = 0.092). The raw pool (main 27.0/80 vs V2 26.5/80) is
misleading — it averages two opposite-signed stratum effects across very
different base rates. **The direction reversal is noise/inconclusive and
PARK is reaffirmed, not rescued.** Full statistics:
`e4c-sf2500-gate-record.md`.
