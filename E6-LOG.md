# E6-LOG — e6-b2: PAIR=29-only fallback (review amendment A6)

Branch `e6-b2`, worktree `/Users/thibaut/ws/morue-e6b2`, created from current
main (53b2ab6; `src/` identical to the E6-b base 4973875 — verified by diff).
Date: 2027-01-01. Local only during implementation; committed and pushed by
the implementer on the main agent's explicit instruction (this supersedes the
original no-commit rule for these two branches).

## What this branch is

The independent review of E6-b (`E6-REVIEW.md` on branch e6-b, verdict
SCREEN WITH FIXES) and amendment A6 in `BASELINE_E6.md` require:

1. the **sealed heldout** as the primary accept/reject signal for tuned
   weights (full dev was burned for variant selection — disclosed);
2. a **winrate gate + fixed-depth A/B before any merge** for `PST_SCALE`
   100→50, which carries a quantified shrink-toward-zero signature
   (reviewer: full-dev Spearman 0.2995→0.2929, decisive bucket up on all
   slices).

This branch is the fallback that stands alone: **BISHOP_PAIR_BONUS 40→29
ONLY**. `PST_SCALE` stays 100 (gene present, identity), `KING_TAPER_CAP`
stays 2400, material values unchanged (320/330/500/900). The behavior-
preserving gene-block refactor from E6-b is included (verified
behavior-identical at start values on branch e6-b: full-dev MAE unchanged at
138.6132, all tests green); the tuner tools themselves live on branch e6-b.

## Diff

- `src/eval.rs`: gene-block refactor (named gene constants inside the
  TUNABLE GENES markers, `PST_SCALE` wrap in `piece_square_value`) +
  `BISHOP_PAIR_BONUS = 29`. Comments adjusted to reference the tuner on
  branch e6-b.
- `src/main.rs`: four hand-computed pin updates in `test_eval_bishop_pair`
  (the only pins the PAIR change touches — verified with the independent
  oracle from branch e6-b, overrides PST_SCALE=100/PAIR=29, across all 48
  static-eval pin cases: exactly these four change):
  - white pair 660 → **649**  (2·(330−20) + 29)
  - black pair −660 → **−649** (mirror)
  - three bishops 990 → **979**  (3·330 − 40 + 29)
  - pair vs lone 350 → **339**  (649 − 310)
  - lone bishop 310 and 2v2 = 0 unchanged (no pair bonus / bonuses cancel)

## Verification (all local, deterministic)

- `cargo test --release`: **139 + 4 pass**, 0 fail (original test count — no
  new test on this branch; the PST-scale mirror test lives on e6-b where
  PST_SCALE≠100). `cargo clippy --release --all-targets`: **0 warnings**.
- Static MAE (main's `tools/static_mae.py`, plus the e6-b `tune_weights.py
  mae` for the canonical equal/endgame/decisive buckets), e6-b2 vs reference
  `/Users/thibaut/ws/morue-main-ref/moruesec`:

  | slice | ref FULL | e6-b2 FULL | Δ | decisive (ref → e6-b2) | Spearman (ref → e6-b2) |
  |---|---|---|---|---|---|
  | full dev (46,553) | 138.6132 | **138.4578** | −0.11% | 403.62 → 403.95 (+0.08%) | 0.300 → 0.298 |
  | subsample (3000) | 139.2260 | **139.0750** | −0.11% | 392.51 → 392.74 (+0.06%) | 0.330 → 0.329 |
  | heldout-local (2000) | 141.4225 | **141.1000** | −0.23% | 425.12 → 424.95 (−0.04%) | 0.295 → 0.295 |

  equal bucket full dev 107.30 → 107.07; endgame 158.43 → 158.39. Sign
  agreement full dev 0.760 → 0.759. **No shrinkage signature**: Spearman and
  sign essentially flat, decisive bucket flat-to-better — unlike PST_SCALE=50
  (e6-b: Spearman −0.0066, decisive +1.55% full dev). Consistent with the
  reviewer's counterfactual that PAIR=29 is real but small (their
  measurement at PST_SCALE=50: −0.25 cp full dev; here at PST_SCALE=100:
  −0.16 cp full dev, −0.32 cp heldout-local).
- Bench d6 vs reference (`tools/search_eval.py bench --depth 6`): max
  |Δscore| **11 cp** (kiwipete cp70→cp59), **no bestmove flips**, KRK mate3
  e2f3 preserved, pawn_endgame/tactical/bookexit scores identical; node
  counts differ slightly (eval-driven cutoffs). nps contested (sibling
  load) — flagged only.
- Oracles (UCI sleep pattern): KRK `1R6/8/8/8/8/7k/4K3/8 w - - 0 1` depths
  5/6/7 — **identical to reference** (mate3, e2f3, 15438 nodes). Stalemate
  `7k/p6p/p3K2P/P7/8/8/8/8 w - - 0 1` depths 4/6/8 — **byte-identical to
  reference** (cp0, e6f7, nodes 258/974/2568; the position has no bishops so
  the PAIR change never fires).
- Self-play vs greedy (`tools/match.py --opponent greedy --games 8
  --movetime 100 --seed 42`): **8W 0D 0L** (reference control also 8/8).

## Status

Fallback ready for the pookie screen. Per amendment A6 the sealed heldout
(11,694, never touched locally) is the primary accept/reject signal; full dev
is confirmation only. The fixed-depth A/B of V2b (e6-b) vs reference requested
by the reviewer is recorded in the E6-LOG.md addendum on branch e6-b.
