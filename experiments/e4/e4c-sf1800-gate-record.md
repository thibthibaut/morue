# E4-c SF1800 @200ms gate record

- Date of gate: 2026-12-31/2027-01-01. Opponent: SF1800. Time control: 200ms/move.
- Arms: E4-c V2 (commit `ff07b10`) vs fresh main (reference).
- Result: **V2 17.0/40 = 42.5% vs main 22.0/40 = 55.0%**, difference **−12.5pp**.
- Scores are game points (win = 1, draw = ½, loss = 0); the two-proportion
  z-test on score rate is the standard engine-testing normal approximation
  (the same model SPRT uses). With draws present the true variance is slightly
  below the binomial maximum, so the test is if anything slightly conservative.

## Statistics (computed exactly, hand-verified)

- p₁ = 17/40 = 0.425, p₂ = 22/40 = 0.550, diff = −0.125.
- Pooled p̄ = 39/80 = 0.4875; SE = √(p̄(1−p̄)(1/40+1/40)) = √0.0124921875 = 0.11177.
- **z = −0.125 / 0.11177 = −1.118**; **two-tailed p = 0.263**, one-tailed p = 0.132.
- Unpooled SE = √(0.425·0.575/40 + 0.55·0.45/40) = 0.11089 → z = −1.127, p = 0.260
  (same conclusion).
- 95% CI for the difference (unpooled): −0.125 ± 1.96·0.11089 = **[−34.2pp, +9.2pp]**.

## Power context (why this gate cannot decide)

- n = 40/arm has a minimum detectable effect of **~31pp** at 80% power
  (α = 0.05 two-tailed).
- Detecting a true 12.5pp difference at 80% power needs **~251 games/arm**.
- Power at a true −12.5pp difference with n = 40/arm is only **~20%**: even if
  V2 were truly 12.5pp worse, this gate would detect it (p < 0.05) only about
  one time in five.

## Interpretation (honest)

- **Inconclusive, directionally negative.** Not significant at any conventional
  level; the point estimate is negative and the CI includes both substantial
  harm (−34pp) and modest gain (+9pp). Pure noise fully explains the result
  (p = 0.26), but so does meaningful harm.
- The pre-registered E4 acceptance rule ("@200ms pookie gate: no significant
  regression") is technically not triggered (p > 0.05), but an underpowered
  non-significant result is **not evidence of no regression**. V2's
  time-control strength is unvalidated.
- Leading systematic hypothesis if the negative direction is real: V2's
  quiescence SEE<0 pruning misses pin-involved winning captures (verified
  channel: 29/17,100 dangerous-direction mis-signs, all pin-involved; 2/72
  out-of-suite bestmove flips @d7, ≤ +10cp — see `e4c-see-review.md`).
  Secondary factor: V2's −54.4% fixed-depth node saving is mostly quiescence
  nodes, which do not extend main-search depth at fixed movetime, so the node
  headline overstates the expected time-control gain.
- **V1 carries no strength claim**: no time-control measurement of V1 exists;
  its evidence is fixed-depth only (−6.6% nodes @d8, missing the pre-registered
  −10% target; 0cp/identical bestmoves on all 21 bench cells) plus a
  movetime sanity match vs greedy (8W 0D 0L, not a strength metric).

## Disposition

Master decision (see `e4c-park-decision.md`): PARK E4-c as pre-registered; any
V1 or pin-aware/allocation-free SEE retry is a NEW pre-registered experiment
with fresh targets and an adequately powered, paired gate. The queued SF2500
@200ms block remains master-owned.
