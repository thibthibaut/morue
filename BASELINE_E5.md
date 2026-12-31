# BASELINE E5 — evaluation batch (pre-registration)

Date: 2026-12-31. Reference: main @ 3c102ad (pre-E3/E4 merges).
Written BEFORE any E5 implementation. Idea source: the E4 research
report `experiments/e4/e4-research-eval.md` (weights from Fruit,
Glaurung, Stockfish-classic, Crafty, MadChess + CPW). Motivation:
the 2026-12-31 time curve shows morue is EVAL-LIMITED (~+110 Elo
per 10× time, below typical) — eval terms are the highest-value
lever. Weakest measured categories: endgames (<10 pieces, static
MAE 158cp) and equal positions (|label|<100, 107cp).

Unlike search experiments, E5 experiments **edit src/eval.rs** (that
is the experiment). Guards adapted accordingly: mirror-symmetry
tests, pinned-FEN value tests, no wild score swings (>100cp on bench
positions flagged), self-play sanity, and the canonical panel
(METRICS.md) for targets. Acceptance rule: same H1-style rule as
BASELINE_E3.md §3 — tests+clippy, oracle suite unchanged, guard
metrics no regression (A4-style bands), pre-registered target
improvement, reviewer verdict no blockers, @200ms pookie gate no
significant regression. MAE screens are run by the main agent on
pookie (dataset lives there); implementers work LOCAL ONLY
(implementation + unit tests + sanity), no commit/push, logs to
<worktree>/E5-LOG.md, archived to experiments/e5/.

Static-MAE guard bands (SE over 46,553 dev positions ≈ 0.5cp):
"no regression" = full dev MAE within +0.5% AND no bucket regresses
by more than +2%; target improvement must exceed these bands.

## E5-a — Passed pawns (tapered + king interaction)

Genes: weight table by rank (start from Fruit mg +10–70 / eg
+20–140 or MadChess eg 4/18/42/75/118/170 — sweep 2-3 tables);
enemy-king-distance bonus (closer defending king = less valuable);
unstoppable/rule-of-the-square variant (big bonus when the passer
cannot be caught). Use the existing phase-taper plumbing (king PST
already tapers).

- Target: **endgame-bucket (<10 pieces) static MAE −3% or more**,
  full dev MAE no regression (band above), equal-bucket no
  regression.
- Guards: mirror symmetry exact; pinned-FEN tests; search MAE@200ms
  within A4 band (screened by main agent).

## E5-b — Drawish scale factors

Genes: opposite-colored-bishops scale (start 8–50/128 sweep);
wrong-colored bishop + rook-pawn vs lone king → scale toward 0;
KBKvK/KNNvK-style near-draw detection at eval level (do NOT
duplicate rule-based draw detection — eval scaling only); rook-vs-
minor endgame scale. Careful: scales multiply the whole eval —
verify sign symmetry and that winning positions are not flattened.

- Target: **equal-position bucket (|label|<100) static MAE −3% or
  more**, full dev MAE no regression, endgame bucket no regression.
- Guards: as E5-a; explicit tests that clear wins stay clear wins
  (scale never flips a >300cp position to <100cp).

## E5-c — Mop-up eval + endgame king activity

Genes: mop-up term pushing the losing king toward edge/corner
(Chess-4.x style: w1·center-manhattan-distance + w2·(14 −
manhattan-distance-between-kings), start w1=4.7, w2=1.6, sweep);
king-pawn tropism in endgames (6:3:2 weighted distance); applied
only when one side is clearly winning (material threshold gene) to
avoid distorting equal positions.

- Target: **endgame-bucket static MAE −3% or more**, full dev MAE
  no regression, equal-bucket no regression (mop-up must not fire
  in equal positions — test this explicitly).
- Guards: as E5-a.

## Also queued (main agent, pookie)

- E2-c revival: doubled+isolated pawns previously improved full dev
  MAE 138.5→137.6 but failed the old over-strict bars; under the
  current H1-style rule it is a KEEP candidate — re-screen on
  pookie against the canonical panel.
- E4 winners (PVS, history, SEE, futility, make/unmake): screens +
  @200ms gates as pookie slots free; merge order planned with the
  band-conflict fix (history×SEE) and node-type gating (futility×
  PVS) handled at merge time.
