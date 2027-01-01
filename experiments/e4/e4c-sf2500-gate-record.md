# E4-c SF2500 @200ms gate record + stratified combined addendum (part 3)

- Date of gate: 2027-01-01 (part 3 completed). Opponent: SF2500. Time control: 200ms/move.
- Arms: E4-c V2 (commit `ff07b10`) vs fresh main (reference).
- Result: **V2 9.5/40 = 23.75% vs main 5.0/40 = 12.5%**, difference **+11.25pp**.
- Addendum to `e4c-park-decision.md` and `e4c-sf1800-gate-record.md`. Docs only;
  no engine runs were performed to produce this record — all statistics are
  computed exactly from the master-supplied gate scores, using the same
  two-proportion z method as the SF1800 record (pooled SE, two-tailed p; the
  normal approximation is if anything slightly conservative with draws present).

## Per-level statistics

- **SF2500**: p₁ = 9.5/40 = 0.2375, p₂ = 5/40 = 0.125, diff = +0.1125.
  Pooled p̄ = 14.5/80 = 0.18125; SE = √(p̄(1−p̄)(1/40+1/40)) = √0.00741992 = 0.08614.
  **z = +1.306; two-tailed p = 0.192**, one-tailed p = 0.096.
  Unpooled SE = √(0.2375·0.7625/40 + 0.125·0.875/40) = 0.08522 → z = +1.320,
  p = 0.187 (same conclusion).
  95% CI for the difference (unpooled): +0.1125 ± 1.96·0.08522 = **[−5.5pp, +28.0pp]**.
- **SF1800** (from `e4c-sf1800-gate-record.md`): diff −12.5pp, z = −1.118,
  two-tailed p = 0.263, 95% CI [−34.2pp, +9.2pp].
- Power context (n = 40/arm, same method as the SF1800 record): minimum
  detectable effect at 80% power ≈ **24pp** at this base rate (≈31pp at SF1800's);
  power at a true +11.25pp difference is only **~26%**; detecting a true 11.25pp
  difference at 80% power needs **~184 games/arm** (pooled-variance method;
  the SF1800 record's equivalent figure is ~251/arm).

## Stratified combined analysis (raw pooling is invalid here)

The two levels have very different base rates (main scores 55.0% at SF1800 vs
12.5% at SF2500), so within-stratum evidence must be combined, not raw scores:

- **Cochran–Mantel–Haenszel-style combined z** (sum of within-stratum count
  deviations from stratum-pooled expectation over summed variances):
  deviations −2.50 (SF1800) and +2.25 (SF2500) points vs expectation;
  variances 9.994 and 5.936; **z = −0.06, two-tailed p = 0.95**.
- **Inverse-variance weighted combined difference**: weights 80.1 (SF1800) and
  134.8 (SF2500 — lower base rate ⇒ smaller per-game variance ⇒ more precision
  per game); combined diff **+2.4pp ± 6.8pp, z = +0.35, p = 0.73**,
  95% CI [−11.0pp, +15.8pp].
- **Interaction (direction-reversal) test**: diff-of-diffs = +23.75pp,
  SE = √(0.11177² + 0.08614²) = 14.11pp, **z = +1.68, two-tailed p = 0.092** —
  the reversal itself is not significant.

## Why the raw pool (main 27.0/80 vs V2 26.5/80) is misleading

- The levels have very different base rates (main 55.0% at SF1800 vs 12.5% at
  SF2500); a point scored at SF1800 and a point scored at SF2500 are not
  exchangeable trials, so the pooled-binomial variance assumption is violated
  (classic Simpson's-paradox setup).
- With equal 40/40 arms the pool mechanically averages the two stratum
  differences: (−12.5 + 11.25)/2 = **−0.63pp** (z = −0.08, p = 0.93). That
  near-zero is an **artifact of two opposite-signed stratum effects
  cancelling**, not evidence of no effect at either level; it hides the
  direction reversal and answers a different question than the gate decision
  requires ("average point difference across these two specific opponents"
  vs "is the candidate different at either level").
- The pool also mis-weights precision: per-game variance p(1−p) is 0.2475 at
  SF1800 vs 0.1094 at SF2500, so SF2500 games carry more information per game
  about a proportion difference; inverse-variance weighting gives SF2500
  134.8 vs 80.1 weight, which the raw pool ignores. With unequal arm sizes the
  raw pool could even reverse sign relative to both stratified estimates.

## Interpretation and disposition

- **The direction reversal is noise / inconclusive.** Neither level is
  significant (p = 0.263 at SF1800, p = 0.192 at SF2500), the interaction is
  not significant (p = 0.092), and both stratified combined tests are null
  (p = 0.95 CMH-style; p = 0.73 inverse-variance). This is the classic
  signature of noise around a null effect with per-stratum SEs of 8–11pp —
  it is **not** evidence that V2 is stronger at SF2500, and it does not
  confirm that V2 is weaker at SF1800.
- **PARK is reaffirmed, not rescued.** The SF2500 +11.25pp point estimate is
  not significant (p = 0.192, CI [−5.5pp, +28.0pp]) and cannot rescue the
  branch; equally, the SF1800 −12.5pp is not a confirmed harm. The honest
  status is: no demonstrated strength difference in either direction at
  n = 40/level; the verified pin-blind pruning channel
  (`e4c-see-review.md`: 29/17,100 dangerous-direction mis-signs, all
  pin-involved; 2/72 out-of-suite bestmove flips @d7, ≤ +10cp) remains
  unquantified with adequate power; and V1 still misses its pre-registered
  node target (−6.6% vs −10% @d8) with no time-control measurement.
- Any retry remains a **NEW pre-registered experiment with fresh targets and
  an adequately powered, paired gate** (≥ ~184–251 games/arm for an 11–12pp
  effect at 80% power), not a continuation or rescue under the E4-c protocol —
  see `e4c-park-decision.md` and the preserved pin suite
  (`e4c-pin-suite-protocol.md`, `e4c-pin-suite.fen`).
