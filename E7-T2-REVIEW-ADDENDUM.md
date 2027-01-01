# E7-T2 Review Addendum — T2-only split for independent gating

- Date: session date. Prepared edit-only while the local CPU token is
  revoked: NO cargo/engine/match/static-screen runs were performed for
  this addendum; all numbers below are either from the original E7
  measurements (recorded in `E7-LOG.md` on branch `e7`) or from the
  PR #8 review verdict relayed by the master agent. NOT pushed; pushes
  wait for the master's CPU token and verification gates.
- Branch: `e7-t2`, based on `df106ee` (E7-T2 bad bishop ONLY — verified
  via `git show df106ee -- src/eval.rs`: no king-tropism/T3 code).
  This branch intentionally contains NO T3 code so it can be gated
  independently of the held T3/combo work.
- Review context: PR #8 (`e7`) review verdict requires a split —
  T2-only is the clean advance candidate; T3/combo is HELD (see
  `e7-t3-fix` branch for the corrected T3 preparation).

## Verdict relayed by the review (master agent)

- **T2-only (`df106ee`) = clean advance candidate**: precise full dev
  **137.8789 cp (−0.53%** vs baseline 138.6132), **dead-draw-inert**,
  **one scan**.
- **T3/combo = HOLD**: the E7 log's claim that the start gene
  "truncates all lone-minor dead draws to exactly +0" is **false**:
  KNNvK reaches **max +3** at start weights and **max +6** at the 2×
  gene, and the taper reaches zero structurally only at phase == 0
  while lone-minor draws sit at phase 320..640.

## T2 dead-draw inertness — analytic verification (no engine needed)

`bad_bishop_penalty` computes, per side and square color,
`bishops × min(own_pawns_on_that_color, 3) × 10`. In the dead-draw
families **KBvK, KNvK, KNNvK there are no pawns at all**, so
`own_pawns_on_that_color = 0` → `min(0, 3) = 0` → penalty = 0 for
every placement, either color, either side to move. The term is
dead-draw-inert **by construction**, not by truncation luck — unlike
the T3 tropism taper, whose zeroing depended on `units × phase < 2400`
and fails for KNNvK (phase 640, up to 12 units at start weights →
12×640/2400 = 3.2 → +3; 24 units capped at 2× weights →
24×640/2400 = 6.4 → +6). KvsK (no bishops) is likewise inert.

## T2 evidence summary (from E7-LOG.md, branch `e7`)

- Fast screen (full dev 46,553, local): full MAE 138.6 → **137.9**
  (rounded; precise review measurement **137.8789, −0.53%**), equal
  bucket 107.3 → 106.3 (−0.93%), ≥20pc 122.0 → 121.0, 10–19 140.4 →
  139.8, <10 endgame 158.4 → 157.7; Spearman/sign flat (0.300/0.760).
  Robust across three genes (−8/−10 per pawn, cap 3/4 → 137.8–137.9);
  the pre-registered start gene (−10, cap 3) is committed here.
- Guards: 141+4 tests pass (pins hand-computed + binary-verified,
  mirror symmetry, turn independence, win-flip counterexample),
  clippy clean, no existing pin changed; bench d6 vs reference all
  |Δ| ≤ 30 cp with zero bestmove flips; KRK mate3 + stalemate oracles
  byte-identical; self-play 8W 0D 0L vs greedy; fastgate d4 vs
  reference 49.2% (89.5/182, within noise).
- Cost: one allocation-free 64-square scan per eval; zero
  dependencies; turn-independent White perspective preserved.

## Status

- Local branch only. **Not pushed, not proposed as approved, not
  merged.** Independent gating (heldout screen + pookie gates) waits
  for the master's CPU token, per the review process.
- E7b gene work is paused until this review is resolved.
