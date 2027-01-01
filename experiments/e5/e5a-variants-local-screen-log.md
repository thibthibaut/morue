# E5-a variants — local static-MAE dev screen (e5-a2 / e5-a3) + scout2 blocked-passer analysis

- Date: 2026-12-31 (late session), local Mac (Apple Silicon). No ssh/pookie use.
- Task: independently build `origin/e5-a2` (7c98d11) and `origin/e5-a3`
  (f1eedcf) in temporary worktrees and run the full local
  `tools/static_mae.py` dev screen; compare against E5-a gene A's
  pookie failure and scout2's blocked/blockaded-passer hypothesis
  (experiments/scout2.md idea #3); fixed-depth fastgate only if the
  static screen passes (candidate as engine A); push this log branch.
  Existing variant branches were NOT edited; nothing merged.
- Method: four detached temp worktrees from origin —
  `/tmp/morue-screen-ref` (main 4546630), `/tmp/morue-screen-a1`
  (origin/e5-a 273efd6), `/tmp/morue-screen-a2` (origin/e5-a2 7c98d11),
  `/tmp/morue-screen-a3` (origin/e5-a3 f1eedcf) — each `cargo build
  --release`, then `python3 tools/static_mae.py --engine <binary>
  --tsv /tmp/sample_dev.tsv --jobs 8` (full clean dev sample,
  n=46,553; heldout NOT touched — sealed). main's src/ is identical
  to the variants' merge-base 7e64c39 (verified by diff), so current
  main is a valid reference.

## 0. Screen validation (two exact reproductions)

The local screen reproduced the canonical panel **to the decimal**:

| engine | full | equal | 100–500 | ≥500 | ≥20pc | 10–19 | <10 | rho | sign |
|---|---|---|---|---|---|---|---|---|---|
| main (local) | **138.6** | **107.3** | **216.4** | **515.8** | **122.0** | **140.4** | **158.4** | **0.300** | **0.760** |
| canonical (pookie) | 138.6 | 107.3 | 216.4 | 515.8 | 122.0 | 140.4 | 158.4 | 0.300 | 0.760 |
| e5-a gene A (local) | **144.6** | **115.1** | **215.3** | **505.6** | **123.1** | **146.5** | **170.7** | **0.298** | **0.759** |
| e5-a gene A (pookie screen) | 144.6 | 115.1 | 215.3 | 505.6 | 123.1 | 146.5 | 170.7 | 0.298 | 0.759 |

Both the reference and the known-failed gene A reproduce exactly, so
local numbers below are directly comparable to the pookie panel.

## 1. Per-variant verdicts (pre-registered target: endgame <10pc MAE
−3% or more [≤153.68]; full dev within +0.5% [≤139.31]; equal bucket
within +2% [≤109.45])

| metric | main | e5-a (gene A) | **e5-a2** | **e5-a3** |
|---|---|---|---|---|
| full dev | 138.6 | 144.6 (+4.3%) | **140.1 (+1.1%)** | **142.0 (+2.5%)** |
| equal \|label\|<100 | 107.3 | 115.1 (+7.3%) | **109.5 (+2.05%)** | **112.1 (+4.5%)** |
| 100–500 | 216.4 | 215.3 (−1.1) | 215.3 (−1.1) | 214.8 (−1.6) |
| ≥500 decisive | 515.8 | 505.6 (−10.2) | 510.1 (−5.7) | 505.8 (−10.0) |
| ≥20 pieces | 122.0 | 123.1 | 122.5 | 122.6 |
| 10–19 pieces | 140.4 | 146.5 | 142.6 | 144.1 |
| **<10 endgame (target)** | 158.4 | 170.7 (+7.8%) | **160.0 (+1.0%)** | **165.2 (+4.3%)** |
| Spearman rho | 0.300 | 0.298 | **0.301** | 0.299 |
| sign agreement | 0.760 | 0.759 | 0.760 | 0.762 |

- **e5-a2: FAIL on all three pre-registered criteria.** Endgame
  +1.0% (target −3%), full dev +1.1% (band +0.5%), equal +2.05%
  (band +2.0%, marginal). Best variant of the batch; rho improves to
  0.301 (best of all four engines) and decisive buckets improve.
- **e5-a3: FAIL on all three, worse than e5-a2.** Endgame +4.3%,
  full +2.5%, equal +4.5%. Removing the king-distance scaling hurt
  (gene C's richer eg table at high ranks overshoots more when the
  defending king is close but the ladder no longer discounts it).
  sign agreement 0.762 is the batch best.
- Ordering: main 138.6 < e5-a2 140.1 < e5-a3 142.0 < e5-a 144.6.
  Every positive-passer-bonus variant is net-negative on full dev
  MAE; all improve the decisive buckets while regressing
  equal/endgame more.

**Fastgate: NOT RUN.** The instruction gated the fixed-depth fastgate
on the static screen passing; both variants failed it, so no
fastgate was run (candidate-as-engine-A gate remains available if
the main agent wants a strength data point anyway:
`tools/fastgate.sh <candidate> <ref-binary> <depth> tools/endgame_suite.fen`).

## 2. Scout2 idea #3 (blocked/blockaded passer) — quantitative test

Scout2 hypothesized E5-a failed partly because it "paid the full rank
bonus to blocked passers". Per-position scores for all four engines
were dumped (`/tmp/e5screen_scores.tsv`, script
`experiments/e5/e5a-local-screen/e5screen_buckets.py`) and bucketed
by passer status (E5-a detection definition; blocked = stop square
occupied by any piece). Sanity check: the no-passer buckets show
**+0.0 delta for every variant** (term does not fire → identical
scores), validating the pipeline.

MAE by sub-bucket (delta vs main):

| bucket | n | main | e5-a | e5-a2 | e5-a3 |
|---|---|---|---|---|---|
| no_passer | 24,436 | 117.6 | +0.0 | +0.0 | +0.0 |
| free_only (all passers unblocked) | 14,624 | 163.5 | +11.6 | +2.4 | +4.7 |
| has_blocked (≥1 blocked passer) | 7,493 | 158.7 | +14.2 | +4.5 | +12.0 |
| endgame & free_only | 5,905 | 164.5 | +14.8 | +0.7 | +4.5 |
| endgame & has_blocked | 2,998 | 150.2 | **+19.5** | +4.9 | **+17.8** |
| endgame (all) | 11,844 | 158.4 | +12.3 | +1.6 | +6.8 |

Share of each variant's endgame regression attributable to
blocked-passer positions: **e5-a 40%, e5-a2 78%, e5-a3 67%**.
Scout2's diagnosis is **confirmed and quantified**: blocked passers
are the single largest damage source, worst in the endgame
(+19.5cp for gene A). e5-a3 (no king-distance ladder) is hit hardest
on blocked passers (+17.8 endgame) — the ladder was doing real work
discounting passers the defending king can reach.

Signed bias (mean score−label, White perspective): main is already
**−7.6cp on has_blocked** (underestimates) and **+10.1/+12.4cp on
endgame passer positions** (overestimates); every variant pushes the
endgame bias further positive (+11.2..+15.2). So a blanket
blocked-passer *penalty* on top of main is not obviously correct
either — main's error on blocked positions is variance-dominated,
not a clean overvaluation.

### Offline simulation: e5-a2 with blocked passers zeroed

`bonus_i = score_e5a2 − score_main` is the exact per-position
passer-term contribution (only eval difference between the binaries).
Simulated variant zeroes the bonus on blocked passers (mixed
free+blocked positions bounded both ways; script
`experiments/e5/e5a-local-screen/e5screen_sim.py`):

| variant | full dev | endgame | equal |
|---|---|---|---|
| main | 138.61 | 158.43 | 107.30 |
| e5-a2 actual | 140.08 | 160.04 | 109.51 |
| SIM blocked=0 (low bound) | 139.35 | 158.79 | 108.43 |
| SIM blocked=0 (high bound) | 139.61 | 159.25 | 108.84 |
| target | ≤139.31 | ≤153.68 | ≤109.45 |

Even zeroing blocked passers entirely leaves the endgame bucket
**+0.36..+0.82 (near neutral, still far from −3%)** and full dev
marginally outside the +0.5% band. The equal bucket would pass.
Free passers also overshoot on their own (gene A +11.6 overall).

## 3. Recommendation

1. **REVERT both e5-a2 and e5-a3 — do not merge.** Neither meets any
   of the three pre-registered criteria; e5-a2 is the less-bad
   variant but still net-negative on full dev MAE.
2. **Close the positive passed-pawn-bonus line.** Four independent
   negative results now span every weight class: E1-H2 (flat,
   exhaustive 120k-table search), E5-a gene A (tapered + king
   distance + unstoppable), e5-a2 (halved, no unstoppable), e5-a3
   (gene C, no interactions), plus the blocked-zeroed simulation.
   Consistent with H2's diagnosis: morue's PAWN_TABLE already prices
   advancement, so an additional positive passer term double-counts
   on this label distribution. The decisive-bucket gains (−5.7..−10.2
   cp at ≥500) are real but an order of magnitude smaller than the
   equal/endgame damage.
3. **Scout2 idea #3 verdict: diagnosis confirmed, prescription
   insufficient.** Blocked passers are the largest damage source
   (40–78% of the endgame regression), but removing their bonus
   entirely only reaches near-neutral — the −3% endgame target is
   unreachable from any positive-bonus configuration. A future
   blocked-passer experiment would have to be **penalty-only**
   (main eval minus a negative term, no positive rank bonus), with
   per-side signed-bias analysis pre-registered — main's aggregate
   bias on blocked positions is already negative (−7.6cp), so the
   sign of the needed correction is not obvious from aggregate data.
4. **Redirect to scout2's other ideas** which target different
   buckets and mechanisms: #1 threat matrix (decisive bucket),
   #2 safe-check king safety (middlegame), #4 pawn-ending scale-UP
   (pawn endings — note every prior scale effort went down, this one
   goes up), #5 material-magnitude scaling (endgame magnitudes).
   e5-a2's rho 0.301 (batch-best ranking) is noted for the record
   but does not satisfy the pre-registered MAE rule.

## 4. Artifacts & reproduction

- Log branch: `e5-a-local-screen` (this file + analysis scripts
  under `experiments/e5/e5a-local-screen/`). Variant branches
  untouched; nothing merged.
- Scripts: `e5screen_buckets.py` (sub-bucket classification +
  4-engine scoring), `e5screen_sim.py` (blocked-zeroed simulation).
  Per-position scores: `/tmp/e5screen_scores.tsv` (ephemeral; 
  regenerate with the scripts).
- Reproduce: `git worktree add --detach /tmp/w origin/e5-a2 && cd
  /tmp/w && cargo build --release`, then
  `python3 /Users/thibaut/ws/morue/tools/static_mae.py --engine
  /tmp/w/target/release/moruesec --tsv /tmp/sample_dev.tsv --jobs 8`.
- Temp worktrees `/tmp/morue-screen-{ref,a1,a2,a3,log}` removed after
  the run; binaries rebuildable from the cited commits.

*Generated by Mistral Vibe. Co-Authored-By: Mistral Vibe <vibe@mistral.ai>*
