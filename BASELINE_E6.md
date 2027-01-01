# BASELINE E6 — novel-idea batch from the ICCA scout (pre-registration)

Date: 2027-01-01. Reference: main @ 4973875. Idea source:
experiments/icca-scout.md (computer-chess.org + linked CPW pages).
Written BEFORE implementation. Acceptance rule: same H1-style rule
(BASELINE_E3.md §3) + canonical panel (METRICS.md) + E5-style static
bands (full dev within +0.5%, no bucket regresses >+2%). Screens by
main agent on pookie; implementers local only, no commit/push (except
where a brief says otherwise), logs to <worktree>/E6-LOG.md.

## E6-a — KPK bitbase recognizer (scout idea #1)

Generate a KPK (king+pawn vs king) win/draw/loss bitbase by retrograde
analysis on the array board (std-only; lazy std::sync::OnceLock is
fine — zero-dep preserved), probe it from the eval (gene: full override
vs blend with static eval), optionally as an interior-node recognizer
in search (stretch). KPK is ~196k positions — generation is cheap.

- Target: endgame-bucket (<10 pieces) static MAE improvement beyond
  band; KPK-subset MAE near zero (bitbase is perfect knowledge).
- Guards: EXHAUSTIVE correctness — self-consistency of the retrograde
  fixpoint + sample verification against an independent brute-force
  python DTM solver (python-chess) written by the implementer; mirror
  symmetry; no regression in other buckets; turn-independence of the
  eval (bitbase WDL is side-to-move — conversion must preserve the
  eval's White-perspective, turn-independent contract; test both
  side-to-move values of the same FEN).

## E6-b — Texel-style joint weight tuner (scout idea #5)

Build tools/tune_weights.py: coordinate-descent local search over
integer weights of EXISTING eval terms (material N/B/R/Q, bishop pair
bonus, king taper cap, global PST scale — gene list fixed in the
brief), minimizing static MAE on a FIXED dev subsample (3000 positions,
seed 42) using the engine's `--eval` batch mode (one process, stdin
batch — fast). Mechanism: patch constants in eval.rs, rebuild (~4s),
batch-eval the subsample, compute MAE, iterate (~5s/candidate).

- Target: tuned weights improve FULL dev static MAE beyond the +0.5%
  band when applied as branch e6-b, with NO bucket regressing >+2%.
- Guards: tune on the subsample ONLY; main agent verifies on full dev
  + sealed heldout spot-check (overfitting check — accept only if
  heldout does not regress); search MAE@200ms within A4 band; all
  existing tests updated with hand-computed pins; the tuner script
  itself committed to tools/ with its search log.

## E6-c — KQKP / KBNK / fortress recognizers (scout ideas #2, #3)

Eval-level recognizers from the scout report (genes and published
conditions in experiments/icca-scout.md):
- KQKP: queen vs pawn on the 7th — stalemate-draw patterns unless the
  attacking king is inside the published win area (Chebyshev >= 4 to
  the promotion square AND Manhattan < 8 per the scout; verify against
  the source before trusting).
- KBNK: mate only in the bishop-color corner — scale the eval by
  corner-distance table instead of flat material.
- Fortress/blockage: ram-fence and published fortress patterns scale
  the advantage toward draw (eval-level; the search-interaction
  beta-narrowing variant is a stretch gene).

- Target: endgame + equal bucket static MAE improvement beyond band.
- Guards: win-flip protection is CRITICAL — every recognizer must have
  an explicit win-area condition and tests proving genuine wins are
  not zeroed (the E5-b OCB lesson); mirror symmetry; pinned tests
  against the published tables; no bucket regresses >+2%.

## Amendment A6 (2027-01-01, from e6b-review — protocol change, logged)

- **Sealed heldout is now the PRIMARY accept/reject signal for tuned
  weights**; full dev is confirmation only. Reason: E6-b variant
  selection used local full-dev metrics (disclosed by the implementer),
  which burns full dev for selection purposes. Sealed heldout was
  never touched by tuning.
- **PST_SCALE carries a shrink-toward-zero risk** (reviewer measured:
  MAE -2.58% but Spearman 0.2995->0.2929, decisive bucket up on all
  slices, predict-0 floor beats the engine on these labels). Therefore
  E6-b requires a winrate gate + fixed-depth A/B before any merge;
  PAIR=29 without PST_SCALE (branch e6-b2) is the fallback that stands
  alone.
