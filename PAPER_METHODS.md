# PAPER METHODS — morue Heuristic Learning (HL) study

Status: **methods documentation — merged via PR #36** (merge
`c19ce26739556f589522caadf3f4e233ad8d7704`, 2027-01-01T12:46:41Z); status
sections refreshed 2027-01-01 on main `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b`
(PR #38 merge; PR #35 merged `f77bb26424ea10a25b3f051d5a88624cf7241f22` just
before) — see §10. Originally drafted on branch `paper-methods` from
main `233dff9` (PR #34 merge) and revised per master HOLD decision +
panel-stats audit. Every claim below cites a merged public doc **except where explicitly
labeled as an unmerged master draft** (see the panel-draft note below). No new
measurements are reported here; no sealed rows are exposed; nothing in this
document is a result. Companion narrative + ledger: `PAPER_NOTES.md`,
`CORRECTIONS.md`, `experiments/metrics.csv`, `experiments.jsonl`.

> **Panel-draft citation note (honest status).** The sealed-panel decision rules
> cited in §6/§7/§10 come from two **final master drafts that are UNMERGED and
> NOT LAUNCH-APPROVED until PR #12 lands** (PR #12 OPEN at this head):
> `/Users/thibaut/ws/morue-master/HELDOUT_PANEL_2027-01-01.md` and
> `/Users/thibaut/ws/morue-master/HELDOUT_PANEL_AMENDMENT_A7.md` (master
> worktree, branch `master-hl`). They are cited as **drafts**, not as merged
> public docs; their own status banners read "PRE-REGISTERED BEFORE ANY
> SEALED-HELDOUT RESULT" and "**LAUNCH STOPPED**: exclusion V4 and paired-SE
> calibration are pending; the V3 pins below are historical reference values and
> MUST NOT be used for launch". Nothing from them is presented as launched,
> merged, or measured.

---

## 1. The HL question

**Question.** Can a coding agent improve a chess engine's playing strength by
having the *feedback signal edit the evaluation code directly* — with no neural
network and no gradient descent — under a pre-registered measurement panel?

**Framing (source: `PLAN.md` §Phase 5).** "Heuristic Learning (HL) = the
feedback signal edits the evaluation **code** directly (no neural net, no
gradient descent); the coding agent is the intelligence source." The BNN/ES
plan was dropped after reading *Beating Neural Nets with Code*
(trinkle23897.github.io/beating-neural-nets); morue's simple, explicit eval
code (piece-square tables + material in `eval.rs`) is "exactly the kind of
policy HL edits well." The eval — not the search — is the diagnosed bottleneck
(`PLAN.md`; `PAPER_NOTES.md` finding F1: time curve ≈ +110 Elo per 10× time,
below the typical +170–230; pre-HL ablation A1 left fixed-depth scores
identical while nodes dropped 45–89%).

## 2. Intervention: code mutation only

- The intervention unit is a **source-code mutation** (an eval-term or
  search-algorithm edit on a branch), never a dataset or weight-file change
  produced outside the review loop. Weights, where tuned, come from measurement
  (screens, Texel-style tuning) — "calibrated over hand-picked"
  (`Readme.md` §Project philosophy, binding).
- Every change is **pre-registered, measured on the canonical panel
  (`METRICS.md`), adversarially reviewed, and logged** in `EXPERIMENTS.md` +
  `experiments/metrics.csv`; **negative results are kept and published**
  (`Readme.md` §Project philosophy).
- Simplicity is a merge criterion; minimum dynamic allocation (zero in hot
  paths if possible) is binding (`Readme.md` §Project philosophy).
- License: AGPL-3.0-only (`Readme.md` §License); the engine borrows *ideas*
  never code from other engines.

## 3. Measurement loops and time budgets

| Loop | Tool / metric | Standard | Contention-immune? |
|---|---|---|---|
| Fast (static) | `hl_measure.py mae` — static full-dev MAE vs lichess cloud-eval cp labels | dev split, fixed sample n=46,553 | yes (no search) |
| Medium | `search_eval.py mae` — search-eval MAE | @200ms movetime, first 2,000 dev positions, reset-per-position | no — exclusive window |
| Slow (gate) | `tools/match.py` — winrate vs SF19 | @200ms movetime, 40-game book-exit paired + Syzygy TB adjudication, vs SF19 `--opponent-elo` 1800/2500, self-contained A/B | no — exclusive window |
| Bench | `search_eval.py bench` | fixed-depth screening | yes (depth-based) |

Sources: `PLAN.md` §Measurement loops; `BASELINE_E3.md` §1 (loop table;
standard TC raised 100ms → 200ms on 2026-12-31 because gains were invisible at
100ms); `METRICS.md` panel.

- **Ship rule** (`PLAN.md`): an eval edit stays only if held-out MAE improves
  AND slow-loop winrate does not regress.
- **Time budgets** (project-owner instruction, 2027-01-01): fast-loop
  measurements ≤ 15 min, slow-loop gates ≤ 1 h. The loop split exists because
  longer TC gives better signal at slower iteration (`BASELINE_E3.md` §1).
- **MAE floor caveat** (`PLAN.md` §Phase 5 baseline): labels come from
  depth-30+ search while morue's output is static — MAE is a *directional
  proxy, not an absolute target*.

## 4. Compute discipline

- **Movetime-based metrics (medium loop, gates, nps) run only in exclusive
  pookie windows** — nothing else runs on pookie during them; verify `uptime` +
  `ps` before launching and before interpreting (`METRICS.md` rule 2;
  `BASELINE_E3.md` §1 contention rule, enforced after the E2-a @2500 incident).
  Depth-based and static measurements are contention-immune and may run in
  parallel.
- **One CPU / jobs ≤ 2 / sequential deterministic gates** (project-owner
  CPU-emergency instruction, 2027-01-01): after a local load spike (load 67 on
  8 cores), all parallel local gates were stopped; the master restarts
  deterministic gates sequentially with jobs ≤ 2 and issues explicit permission
  per worktree. Pookie movetime gates are exclusive — not to be touched by
  other agents.
- `conditions` column records `clean` (verified/exclusive-window pookie run),
  `contested` (known CPU contention — treated as lower bound), `clean-local`,
  `noisy-local`, `derived` (`METRICS.md` schema). Contested movetime results
  are flagged, never silently used (F3: the same main binary scored 6.2% vs
  SF2500 under contention but 18.8% clean later, z≈2.6, p≈0.01).

## 5. Consistent primary/secondary metrics and protocol separation

**Primary eval-quality metric:** static full-dev MAE vs lichess cloud-eval
labels on the fixed canonical dev sample (n=46,553, md5 `c69bf273…`) —
contention-immune, identical positions for every variant
(`PAPER_NOTES.md` paper-series addendum; `METRICS.md` panel #1).

**Primary strength metric:** winrate vs SF19 UCI_Elo 1800/2500 in @200ms
movetime book-exit paired gates with Syzygy TB adjudication and a
**self-contained same-session main reference arm** (`METRICS.md` panel #4).
Winrates are the reportable strength metric; SF UCI_Elo logistic inversions are
ballparks only (scale proven uncalibrated: inversions of the same engine
disagree by **≈590 Elo across the three rating-curve points** — ≈1774 / ≈2246 /
≈2364 vs SF1800/2500/3000 @500ms, i.e. **≈470 Elo between the 1800 and 2500
points** (2246−1774=472; `BASELINE_E3.md` §1 states ~450) — `METRICS.md` rule 3;
`PAPER_NOTES.md` F4; `BASELINE_E3.md` §1).

**Secondary medium-loop metric:** search-eval MAE @200ms, first 2,000 dev
positions, reset-per-position (`METRICS.md` panel #3).

**Protocol separation (enforced in `tools/build_paper_series.py` +
`tools/plot_paper_series.py`, PR #23; rules in `METRICS.md` and the
`PAPER_NOTES.md` addendum):**
1. Fixed-depth fastgates are **never mixed** with @200ms movetime gates.
2. Candidate and reference arms are always **separate rows/series**
   (`arm=candidate|reference`); gate/fastgate metrics record the candidate
   arm's winrate, the reference arm in notes/`_mainref` rows (`METRICS.md`
   schema).
3. Static measurements are three separate series, never averaged: pookie-clean
   1dp (`static-v1`/clean), pookie-run precise 6dp (`static-v1-precise`/clean),
   local-precise (`clean-local`).
4. First-gate (n=40) and extended (n=80) campaigns are separate series.
5. Legacy protocols (100ms/50ms/startpos/no-reset/timecurve/ratingcurve) are
   excluded from @200ms plots.
6. Cross-level pooled/combined aggregates are excluded from single-level plots.
7. **Sealed heldout rows never enter the paper series** (dev-only plots).
8. Pending/non-numeric/derived-duplicate values are never evidence.
9. `metrics.csv` is **append-only** — never overwrite a row; append with its
   protocol tag (`METRICS.md`; correction history in `CORRECTIONS.md`).

**Plots.** `experiments/paper/series.csv` (226 rows: 53 INCLUDE / 173 EXCLUDE,
every row with an explicit reason) + three SVGs (static full-dev MAE 16
points/3 series; search MAE@200ms 13 points/1 series; winrate vs SF1800/SF2500
24 points/8 arm/campaign-separated series). Intervals only where raw n exists
(Wilson 95% for winrates; documented SE bands for MAE). SVG timestamps are
reproducible via `SOURCE_DATE_EPOCH` (fixed default 2027-01-01T00:00:00Z) —
regeneration is byte-identical. Markers are per-experiment measurements, **not
merge verdicts** (`METRICS.md` paper-figure toolchain; PR #23).

**Plot validity note:** `experiments/metrics.csv` is **unchanged through the
PR #36/#29/#37/#35/#38 merges** (sha256
`1b888b188b2ddd0ce1c3e0f60746857d77b974622466ffd68dfdf558b0aa11ba`,
re-verified on main `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b`) — all five
were status/docs/tooling-only — so the existing PR #23 plots remain valid as
built.

## 6. Pre-registration, holdouts, multiplicity

- **Pre-registration pattern** (`BASELINE_E3.md`): the baseline document is
  written BEFORE any hypothesis is implemented or measured; acceptance rules
  (H1-style KEEP rule: tests+clippy pass, oracle suite unchanged, panel guards)
  are fixed then; results are appended after measurement. Amendments are logged
  transparently (`METRICS.md` rule 1; **amendments A1–A6 recorded in repo docs**
  — `BASELINE_E3.md`/`BASELINE_E4.md`/`BASELINE_E6.md`/`CORRECTIONS.md`;
  **A7 exists only as a final master draft, UNMERGED** (branch `master-hl`,
  files in the master worktree; open item O-15) — and the panel is
  **LAUNCH STOPPED**, not merely "A7 pending": see the PR #12 bullet below).
- **Sealed heldout** (11,694 positions): main-agent spot-checks only
  (`METRICS.md` panel #2). **Amendment A6**: for tuned weights the sealed
  heldout is the PRIMARY accept/reject signal (full dev was burned for variant
  selection in E6-b) + winrate gate + fixed-depth A/B required before merge
  (`BASELINE_E6.md` §A6; F5/F9).
- **PR #12 one-shot sealed panel — LAUNCH STOPPED** (final master drafts
  `HELDOUT_PANEL_2027-01-01.md` + `HELDOUT_PANEL_AMENDMENT_A7.md`, master
  worktree branch `master-hl`; **UNMERGED / NOT LAUNCH-APPROVED until PR #12
  lands** — PR #12 OPEN): pre-registered with candidates + hashes fixed BEFORE
  any sealed result. Per the drafts' own status banners: **LAUNCH STOPPED
  pending (a) V4 exclusion aggregate overlap and (b) paired-SE calibration**;
  the **V3 pins are historical reference values and MUST NOT BE USED for
  launch** (the public PR #24 G1 audit found v3 missed raw `.fen` list lines
  and color-reversed forms; a v4 true-superset candidate is being generated
  with those public keys; **no v4 overlap result exists yet** — if v4 has any
  sealed overlap the small panel aborts rather than deleting rows post hoc;
  before any run the launcher must be amended to the v4 SHA/count and
  master-measured aggregate controls). No sealed panel has run; sealed heldout
  untouched (`CORRECTIONS.md` O-15; `PAPER_NOTES.md` F9; draft A7.6).
- **Fresh holdout protocol** (`FRESH_HOLDOUT_PROTOCOL.md`, PR #27 tooling
  merged): one sealed confirmation panel (n=232,000 requested, seed 20270101),
  no train/dev split, **no gene shopping**, no resampling until a preferred
  result appears; an eval-changing follow-up requires a new independently
  pre-registered fresh holdout from previously unused data. Status: tool
  approved (independent sign-off) — **NO scan run, no sample, no results**
  (jsonl `sampler-signoff-fresh-holdout-merged-2027-01-01`). **Draft A7.4
  sizing (final master draft, UNMERGED)**: reference arithmetic at SD₀ for 80%
  power at one-sided α=0.05 for a 0.71 cp effect gives **n≥142,738
  single-test / n≥231,704 family-5**; round up to **150,000** (one preferred
  candidate per line) or **232,000** (full family remains) **only if the
  recomputed requirement still fits**. After any upward calibration
  (SD★_full > SD₀), all requirements are **recomputed before any fresh scan**:
  sample size scales by (SD★_full/SD₀)², MDE scales linearly by
  SD★_full/SD₀, and power is **recomputed, not scaled** (at ratio 1.25:
  ≈0.141 single-test / ≈0.0395 at Holm step 1); **no fresh scan may use the
  reference sizing after an upward calibration revision** — otherwise increase
  the pre-registered sample or park-on-inconclusive (draft A7.4).
- **E8 pre-registration rev 5** (`BASELINE_E8.md`, PR #11): card order fixed
  (A king ray/battery → C trade-down → T threat matrix → B optional → E8-c′
  last); "No engine evaluation has been run for any revision"; E8 is not among
  the PR #12 admitted candidates, so a **fresh pre-registered holdout is
  required before ANY E8 engine evaluation**.
- **Post-hoc hypotheses** (`REGENERATED_REPORT.md` §4, PR #33): R1/R2/R3 are
  ALL POST-HOC and each **REQUIRES FRESH PRE-REGISTRATION** (fresh holdout per
  `FRESH_HOLDOUT_PROTOCOL.md`) BEFORE any engine evaluation — not part of the
  pre-registered E8 card set, must not be evaluated on existing panels.
- **Multiplicity controls**: extended-gate methodology (first n=40 gates that
  looked positive were flipped by extended n=80 gates — F3); E7 T3/combo HELD
  partly for multiplicity/sub-noise issues while T2-only advanced (PR #8
  review, `PAPER_NOTES.md` F9); E4-b retry requires "a new pre-registered
  powered/paired design" (PR #17 PARK record); pre-registered noise bands
  defined from SEs BEFORE seeing results (A4 search-MAE band SE ≈ 2–3 cp over
  2,000; E5 static bands use an **asserted SE floor ≈ 0.5 cp** over 46,553 —
  `BASELINE_E5.md`; per master/panel-stats audit 2027-01-01 this is an
  **asserted floor, not a measured SE** — the public single-MAE measured SE is
  **~0.8332 cp** — F3).
- **Draft A7 multiplicity (final master draft, UNMERGED — not launch-approved)**:
  exactly **one confirmatory improvement family — full-MAE decisions** for the
  three improvement claimants (`e7-t2-only`, `e7-combo`, `e2c-revival`) under
  overall **Holm–Bonferroni α=0.05**, with the original five-candidate
  denominator retained conservatively as **denominators 5, 4, 3** (bars not
  relaxed post hoc). Reference bars at the asserted SD₀ floor and n=11,694
  (SE MAE ≈ 0.9976 cp): single-test one-sided α=0.05 → 1.6409 cp; Holm step 1
  α/5=0.01 → 2.3208 cp; step 2 α/4=0.0125 → 2.2361 cp; step 3 α/3≈0.01667 →
  2.1230 cp. **`e6b2-pair29` is a separate no-alpha fallback**: evaluated by
  non-inferiority guards only, contributing **no improvement p-value and
  consuming no alpha**; Spearman rho and sign agreement are **non-inferiority
  guards only** under existing bands, consuming no alpha. **SE-scaled decision
  zones** (draft A7.3): `d > G + 1·SE` → FAIL_CLEAR; `|d − G| ≤ 1·SE` →
  **PARK_INCONCLUSIVE** (boundaries inclusive); `d < G − 1·SE` → guard passes;
  an improvement bar within 1 SE parks; a clear failure to improve without a
  guard breach is PARK, not reject-on-null; no metric may be dropped because it
  is inconvenient. **Strict Holm step-down halt** in ascending improvement-p
  order with denominators 5, 4, 3, applied mechanically before the hierarchy
  (T2 preferred; combo eligible only when T2 is not PASS and combo itself was
  confirmed before any halt; E2-c independent). Guard lines: full-MAE
  non-inferiority `G = 0.005 × main full MAE`; rho/sign `0.005/0.003`; buckets
  `G = max(0.02 × main bucket MAE, 1.5 × bucket SE)` over equal, 100–500, ≥500,
  the additive `|label|≥300` decisive aggregate, ≥20pc, 10–19pc, <10pc (missing
  buckets abort). Power honesty: at n=11,694 the 80%-power MDE is **2.4805 cp
  single-test / 3.1604 cp family-5**, and power for a 0.71 cp effect is
  **0.175 single-test / 0.053 at the Holm first step** — small effects are
  expected to park; an underpowered null is not refutation. PASS_ELIGIBLE
  requires the applicable full-MAE improvement (or e6b2 no-regression decision)
  AND every existing guard AND no inconclusive required metric;
  `tools/heldout_panel_decisions.py` (**pending — required before launch**)
  must mechanically emit advisory PASS_ELIGIBLE / PARK_INCONCLUSIVE /
  FAIL_CLEAR evidence — **never an automatic merge** (draft A7.2/A7.3/A7.7).

## 7. Paired-SE calibration status (honest)

**Gate-specific limitation (kept distinct from the panel draft below).**
- Gate **design** is paired at the position level: book-exit paired starts
  (`book_exits20.fen`, games-per-fen 2, colors reversed) + self-contained
  same-session reference arm (`METRICS.md` panel #4).
- Gate **inference as documented** is the **two-proportion z/p** vs the
  reference arm (`METRICS.md` panel #4) — i.e., arms treated as independent
  proportions, not a paired-SE (e.g., McNemar-style) analysis. Stratified
  combined statistics (CMH-style / inverse-variance) were used for the E4-c
  completed gate (`metrics.csv` E4-c `review_verdict` row, PR #21).
- **Empirical noise evidence**: the same-binary main reference @200ms vs SF1800
  varies by session — observed same-session reference values span **49.4–55.6%**
  across ledger gate sessions (F3 records 50.0/55.0/53.8/55.0; the full
  49.4–55.6 range verified against all ledger reference-arm @1800 values in the
  PR #23 regeneration). This bounds what n=40/arm can resolve and motivates the
  self-contained A/B rule.
- **Gate limitation (stated, not hidden):** no merged doc records a calibration
  of gate two-proportion inference against known-null sessions; a fully
  powered/paired design is explicitly required for retries (E4-b PARK record,
  PR #17). Treat small-n gate z/p values as indicative, not confirmatory (F3).
  (PR #37 **MERGED** `2a07daf9f1e8a1a405f179423b2be3caf48e41f5` as tooling
  only — PUBLIC-DEV CALIBRATION TOOLING ONLY / NO REAL RUN / TOKEN REQUIRED
  per its body; synthetic tests only; **production calibration UNRUN** — not
  evidence; see §10).

**Panel paired-SE calibration — final master draft A7.3 (UNMERGED / NOT
LAUNCH-APPROVED until PR #12 lands; required before launch per the draft).**
- **Paired estimand**: on identical positions, `d_i = |candidate_i − label_i| −
  |main_i − label_i|`; sign uses the analogous correctness-indicator difference
  in {−1, 0, +1} on `|label|≥100`. The exact four admitted candidates (`e2c`,
  `e6b2`, `e7-t2`, `e7-combo`) are evaluated on **public dev only** to estimate
  variance — never to select a gene or candidate.
- **Exact asserted floor**: **`SD₀ = 0.5 × sqrt(46,553) = 107.88072116926175 cp`**
  for MAE metrics (verified arithmetically), worst-case **`SD₀_sign = 0.5`**.
- **Calibrated SD**: **`SD★ = max(SD₀, 1.25 × max_candidate paired sample
  SD(d_i))`** — the 1.25 factor is an empirical heavy-tail margin (public
  bootstrap maximum 1.2005, only a 4.12% buffer), **not** a universal 95% UCB;
  the max includes `e6b2` although it consumes no improvement alpha.
- **Asserted/runtime floors**: the calibration JSON records
  `n_prop = dev_n × 11,694/46,553`, `exact_asserted = SD₀/sqrt(n_prop)` (full:
  **0.9976134511** cp), the legacy printed references (full 0.9976134511;
  equal 1.09; 100–500 2.89; ≥500 4.71; ≥20pc 1.70; 10–19 1.58; endgame 1.98;
  decisive 3.27 — the 3.27 is the SD₀-model reference for **`|label|≥300`**,
  not `|label|≥100`), and **`asserted = max(exact_asserted, legacy_reference)`**.
  At runtime **`SE = max(asserted, SD★/sqrt(actual_sealed_n))`** with mechanical
  assertions SE≥asserted and SE≥SD₀/sqrt(actual n); sign/rho analogous
  (`SE_rho = 1/sqrt(11,694)` exactly; rho/sign are guard-only yardsticks, not
  claimed exact paired CIs, and consume no alpha). Missing calibration/
  provenance, zero counts, invalid ranges, or a floor violation **abort**.
- **Calibration JSON pin**: records public-dev SHA/count, exact source and
  binary hashes, scorer SHA, candidate-set hash, exact dev bucket counts,
  full-precision constants, and per-metric paired SDs; **its SHA is pinned
  before sealed STARTED**. The worksheet reports asserted, calibrated, and
  final SEs plus sensitivity; decisions use only the final SE.
- **Transportability caveat (irreducible)**: dev→sealed SD transportability
  remains an assumption — **the floor is a minimum, not an adequacy
  guarantee**. Mitigations: exact legacy floors, SD₀ floor, 1.25 margin,
  four-candidate max, one-shot design, PARK-on-inconclusive. **Any
  candidate-set change invalidates the calibration and requires amendment.**
- **E5 ~0.5 cp is an asserted floor, NOT a measured SE**: `BASELINE_E5.md`'s
  "SE over 46,553 dev positions ≈ 0.5cp" equals SD₀/sqrt(46,553) = 0.5 by
  construction — an asserted floor. Per the master/panel-stats audit
  (2027-01-01), the **public single-MAE measured SE is ~0.8332 cp**. Plots draw
  the documented bands (static asserted floor ±0.5 cp over n=46,553 per
  `BASELINE_E5.md`; ±2–3 cp search over n=2,000 per `BASELINE_E4.md` §A4) only
  for rows with recorded n (`METRICS.md` paper-figure toolchain) — they are
  documented bands, not measured paired-SE intervals; Wilson 95% intervals are
  drawn only where raw n is recorded.

## 8. Negative and inconclusive results (kept and published)

Per `Readme.md` philosophy ("Negative results are kept and published"); full
ledger in `PAPER_NOTES.md` §(b) + `experiments/metrics.csv`:

| Experiment | Result | Verdict (source) |
|---|---|---|
| E3-a LMR | −54.1% bench nodes @d8 → combined n=240/arm gate 35.6% vs ~36% (dead neutral) | **NO MERGE** (F2; `EXPERIMENTS.md` §E3 final verdicts) |
| E3-b aspiration | −12.52% nodes, byte-identical scores → +1.3pp, p=0.774 | **NO MERGE** (F2) |
| E3-c corrhist | persistence does not help (104.9 vs 102.2, confounded with warm TT) | **REVERT** per pre-registered rule |
| E4-b history | −42.9% nodes; gate COMPLETE NEUTRAL (@1800 53.8 vs 53.8, p=1.0) | **PARK** (PR #17; keep rule not met) |
| E4-c SEE V2 | −54.4% nodes; completed gate: SF1800 42.5% vs 55.0% (p=0.263), SF2500 23.75% vs 12.5% (p=0.192), stratified combined null | **PARK reaffirmed** after completed gate (PRs #18/#21) |
| E5-a passed pawns | +4.3% full dev FAIL; endgame bucket regressed | **REJECTED** (F7) |
| E5-a2/a3 variants | 140.1 (+1.1%) / 142.0 (+2.5%) vs main 138.6 — both FAIL | negative screens in main docs via PR #15 (ledger gap O-16) |
| E5-b drawish | −1.5% full dev; equal bucket −2.3% vs −3% target | target just missed (F7) |
| E5-b2 / E5-b3 | −2.22% / −1.15% equal bucket vs pre-registered −3% target; guards pass | **FAIL pre-registered target** (PR #22; b3 ablation answered: ~half zeroing / ~half OCB-RvM) |
| E5-c mop-up | +0.87% FAIL; endgame regressed against an improvement target | **NO MERGE as-is** (F7) |
| E6-b V2b (Texel-tuned) | largest MAE gain (−2.58%) BUT Spearman/sign drop (shrink-toward-zero) + canonical 100–500 bucket +2.207% guard breach | **REJECT_V2B** (PR #7 master; F9) |
| E6-c recognizers | fortress predicate caps genuine wins to zero (counterexample FENs); target miss | **CLOSED_REJECTED** (PRs #6/#14; F9) |
| E7 combo/T3 | −0.56% precise but sub-noise rho/sign, dead-draw inflation, multiplicity | **HOLD** (PR #8); T2-only advanced to gates |
| Depth-8 no-bestmove anomaly | **NOT REPRODUCED** (same binary sha256; `bestmove b3c4`, nodes 6,368,503); original cause UNDETERMINED (driver preserved no returncode/stderr) | watch note kept; not a current E8 blocker (`analysis/bench/ANOMALIES.md` rev 3; C-26) |

**Counterpoint for honesty** (F2): E4-e make/unmake (time ratio 0.730–0.739 at
d7) **did** convert at fixed movetime in its screen (search MAE 100.4 vs 101.2)
— wall-clock savings can convert even when node-count savings don't; pookie
timing confirmation still pending.

## 9. Confounding (documented)

1. **game_09 adjudication misclassified as a draw** (`games/README.md`;
   `ANALYSIS.md` caveat block; `REGENERATED_REPORT.md` §1): the only game at
   the 160-ply cap (book/SF1800/morue Black), recorded `1/2-1/2`/draw by the
   pre-hardening tool. Recorded match total **6W-5L-13D → read as 6W-5L-12D +
   1 adjudicated**; all 24 historical games lack `termination`/`adjudicated`
   fields and all historical outputs predate the tooling hardening, so any
   win-rate drawn from them inherits the error. The merged PR #33 report
   documents the corrected per-cut accounting (machine-generated from
   historical PGN replay; 23/23 normally-ended games match recorded results
   exactly); historical files preserved as-is. The 24-game match itself is
   movetime **150ms** under load 15.2–34.1 (mean 20.7) on 8 cores — contested,
   indicative only, and **not ledgered as metric rows**.
2. **R2 phase/material confound** (`REGENERATED_REPORT.md` §4, reviewer caveat
   added pre-merge at head `4e909bc`): the raw side-to-move static-eval swing
   (~500 cp: white-to-move +174.1 cp n=146 vs black-to-move −326.0 cp n=41) is
   **largely phase/material composition, not a pure tempo effect** —
   black-to-move rows are 39/41 endgame-phase; endgame rows overall average
   −61.3 cp vs middlegame +229.0 cp. R2 is POST-HOC and requires fresh
   pre-registration.
3. **Label-distribution confound** (F5): 83.5% of heldout labels are |cp|<100,
   so trivial predict-0 MAE (71.6) beats BasicEval (140.3) on plain MAE; on
   decisive positions (|label|≥100) the ordering flips. MAE alone cannot
   distinguish real signal from shrink-toward-zero (F9; Amendment A6).
4. **Loss-position sampling confound** (`ANALYSIS.md` §3): eval_compare bucket
   signs are confounded by game outcome (sample is loss positions only) — "use
   magnitudes + case studies, re-measure on a neutral sample before tuning."
   eval_compare uses SF19-NNUE labels — never mixable with `static_mae_dev`
   lichess cloud-eval labels.
5. **CPU contention** (F3): corrupted movetime metrics during the E2-a gate
   window (6.2% vs 18.8% clean later, z≈2.6) → exclusive-window rule.
6. **Harness semantics** (F6): `search_eval.py mae` sends `ucinewgame` before
   every position (measures only within-search learning); SF19 refuses static
   eval in check (43/230 loss positions excluded from eval_compare); SF19
   UCI_Elo defaults to 1320 (first baseline void — F4).
7. **Post-hoc selection** (F6): E4-d margin 50 chosen on the same suite used
   to validate it; E2-a's constant sim-tuned 30→40 to clear a pre-registered
   bar (missed by 0.0003 at +30) — both logged transparently.

## 10. Honest current status (2027-01-01, main `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b` = PR #38 merge; refreshed after the PR #36 `c19ce26739556f589522caadf3f4e233ad8d7704` / PR #29 `0c7da0d8798dc2fba91c19ba9ef084113e476387` / PR #37 `2a07daf9f1e8a1a405f179423b2be3caf48e41f5` / PR #35 `f77bb26424ea10a25b3f051d5a88624cf7241f22` / PR #38 `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b` merges)

**No confirmatory panel evidence exists yet.** Specifically:

- **Sealed panel LAUNCH STOPPED — no sealed panel has run.** Per the final
  master drafts (`HELDOUT_PANEL_2027-01-01.md` + `HELDOUT_PANEL_AMENDMENT_A7.md`,
  master worktree branch `master-hl`; **UNMERGED / NOT LAUNCH-APPROVED until
  PR #12 lands** — PR #12 still OPEN): launch is stopped pending **(a) V4 exclusion
  aggregate overlap** (v4 SHA/count + master-measured aggregate controls —
  sealed overlap 0, exclusion-vs-itself, exclusion-vs-dev; **no v4 overlap
  result exists yet**; any sealed overlap aborts the small panel rather than
  deleting rows post hoc) and **(b) paired-SE calibration** (draft A7.3
  calibration JSON SHA pinned before sealed STARTED). **The V3 pins are
  historical reference values and MUST NOT BE USED for launch** (v3 missed raw
  `.fen` list lines and color-reversed forms per the public PR #24 G1 audit).
  Sealed heldout untouched (`CORRECTIONS.md` O-15; `PAPER_NOTES.md` F9; draft
  A7.6/A7.7). **Status update 2027-01-01 (master/panel-stats instruction)**:
  the **V4 gate + runbook have independent GO but the real overlap is NOT
  RUN**; the **panel decision/launcher has independent sign-off** with checkpoint
  `a19f95081a2afff7bd1840791cdd96d0320079b9` — remains **LOCAL/UNPUBLISHED,
  not merged evidence** (not present in any public PR; owner instruction).
  **No V4/calibration/panel success is claimed.**
- **PR #37 calibration tooling MERGED but production calibration UNRUN** —
  merge `2a07daf9f1e8a1a405f179423b2be3caf48e41f5` (2027-01-01T12:56:20Z):
  5 new files only (`tools/paired_se_calibrate.py`,
  `tools/run_calibration_production.py`, `PRE-REGISTRATION.md`,
  `tests/test_paired_se_calibrate.py`, `tests/test_run_calibration_production.py`);
  per PR body: PUBLIC-DEV CALIBRATION TOOLING ONLY / NO REAL RUN / TOKEN
  REQUIRED — no production run performed, master-granted public-dev CPU token
  required before any real execution; research-eval core arithmetic sign-off
  stands; **runbook v3 is READY at owner-supplied SHA-256
  `cd47c5a21bbacbc11b74078d562babbad3c6c0a385ca577937c523db1af407e5`**,
  with offline `uv` Python 3.12 verified on pookie (owner/master instruction
  2027-01-01; not re-run for this docs-only update); **production calibration
  remains UNRUN / token-gated**. **No calibration success is claimed.**
- **No fresh-holdout scan run** — PR #27 delivered the sampling *tool* +
  independent sign-off only; no sample drawn, no results (jsonl
  `sampler-signoff-fresh-holdout-merged-2027-01-01`; `FRESH_HOLDOUT_PROTOCOL.md`
  status section). Draft A7.4 additionally requires **recomputation of the
  150k/232k sizing after any upward calibration** before any fresh scan (§6).
- **G1+R5 READY for a FUTURE master token but UNRUN; comparator AND protocol
  GO** — E7b occupied-only candidate (PR #24, OPEN): exact head
  `592500e6abad406d83f62ea6365f326c49930069` (public on origin
  `refs/heads/e7b-t1-occupied` + PR head ref, verified via `gh`/`git ls-remote`
  2027-01-01). Owner/master instruction 2027-01-01 records **both comparator
  and protocol GO** at this head: comparator `experiments/e7b/g1_compare_d6.py`
  content SHA-256 `14849d2b04680ffc3a335c39215ea3e71a6d70bebd0858bd752781164d256289`;
  runbook `E7B-G1-R5-RUNBOOK-DRAFT.md` content SHA-256
  `d77c1b92645f33b7eac238f5cf02ffb35b26d60c215dcb4bceba39bf811f50cf` (both
  hashes re-computed locally for this docs update). This GO is a
  review/readiness verdict, **not a CPU token or execution authorization**. The
  comparator + 29 new tests (62 total OK, 1 skipped) remain tooling/status only;
  **G1+R5 are ready for a FUTURE master token but still UNRUN** — no gate has
  run, no result is claimed, and R5 must share the later master-approved G1+R5
  token (jsonl `pr24-e7b-t1-occupied-only-2027-01-01`; earlier round-3 head
  `f4fda23df9bef2d6db0f1f449dc5fdbdfa126de6` retained as history).
- **No OPT timing results** — PR #20 opt-2-attack (OPEN) remains a technical
  pass only; clean d7/d8 timing pending a Mac-local window; wall-time fields
  from the load-elevated run are not used (jsonl
  `pr20-opt2-attack-technical-pass-2027-01-01`). **OPT3 (PR #31, OPEN): Phase A NOT RUN /
  execution HELD pending the binding A/B protocol** — public PR head
  `596c72a0622824918be0dffbfe3e60b39b891cc3` (PR body: no
  cargo/engine/bench/allocation/timing command has run; no candidate binary
  SHA, no measured result). **Dated addendum 2027-01-01 ~13:15 UTC**
  (master/reviewer-supplied local evidence): **e4c-review GO** for the
  **LOCAL/UNPUBLISHED** OPT3 draft content SHA-256
  `3c1212d7dce92d7de92fd10b09a1b9ade185efadce1e8d0221002b92ced7df8a` —
  **detached worktrees + remap are sufficient; no git-archive is required**.
  Artifact: `/Users/thibaut/ws/morue-opt3-legal-retain/target/opt3/PHASE_A_RUNBOOK.md`
  (**not on origin**; local SHA-256 re-computed and matched). This GO covers
  recipe sufficiency only, not execution authorization. Independently,
  **panel-tool-review NO-GO for ADVANCE pin certification** until either
  **same-toolchain duplicate-root A/B evidence** or a **fixed raw-flag harness
  recipe** is supplied. **Pins are NOT certified; the recipe is NOT fully
  execution-ready; Phase A remains NOT RUN and execution remains HELD pending
  the binding A/B protocol — not evidence.**
- **No E8 engine evaluation** for any revision (`BASELINE_E8.md` rev 5 header);
  E8 requires a fresh pre-registered holdout first.
- **PR #33 regenerated report is merged but post-hoc** — file processing of
  historical data only; its hypotheses require fresh pre-registration (§6, §9).
- **Merged since the last status refresh** (public merge SHAs via `gh`; prior
  merge history kept): **PR #36** `c19ce26739556f589522caadf3f4e233ad8d7704`
  (2027-01-01T12:46:41Z — this methods doc; message-normalized single-commit
  history); **PR #29** `0c7da0d8798dc2fba91c19ba9ef084113e476387`
  (2027-01-01T12:48:18Z — E9 knight-outpost card `experiments/e9/outpost-card.md`,
  docs-only proposal record; still PROPOSAL / NOT APPROVED / NO CODE — merging
  the doc does not approve the proposal); **PR #37**
  `2a07daf9f1e8a1a405f179423b2be3caf48e41f5` (2027-01-01T12:56:20Z — calibration
  tooling; see bullet above); **PR #35** `f77bb26424ea10a25b3f051d5a88624cf7241f22`
  (2027-01-01T13:04:35Z — R1 queenless rook-endgame card
  `PROPOSAL_R1_QUEENLESS_ROOK_ENDGAME.md` rev 4.1, **docs-only proposal record,
  NOT admitted to any panel** — merging the doc does not admit the proposal;
  card banner remains POST-HOC / NOT APPROVED / NO CODE); **PR #38**
  `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b` (2027-01-01T13:04:44Z — TT Upper
  best-seen move card `experiments/e10/tt-upper-bestmove-card.md`, **docs-only
  proposal record, NOT admitted** — banner remains PROPOSAL / NOT APPROVED /
  NO CODE / NO ENGINE RUN).

**Open eval/strength/allocation candidates and proposals — all `not_evidence` (verified OPEN via `gh pr list` 2027-01-01):**

| PR | Candidate | Status (source) |
|---|---|---|
| #19 | E7 T2-only `df106ee` (bad-bishop penalty) | OPEN; ledgered precise screen 137.8789 (−0.53%) exists on main, but bar margin ~0.04cp so sealed/strength evidence still necessary (F9); any new PR #19 values not on main |
| #20 | OPT2 opt-2-attack (allocation) | OPEN — TECHNICAL PASS / TIMING PENDING / NOT MERGE APPROVED; `not_evidence` (jsonl) |
| #24 | E7b-T1 occupied-only gene b | OPEN — CANDIDATE, **comparator + protocol GO; G1+R5 ready for a FUTURE master token but UNRUN**; exact head `592500e6abad406d83f62ea6365f326c49930069` (comparator SHA-256 `14849d2b…`; runbook SHA-256 `d77c1b92…`; GO per owner/master instruction 2027-01-01; no gate result); `not_evidence_for_merge` (jsonl) |
| #31 | OPT3 legal-move retain (allocation) | OPEN — **Phase A NOT RUN / execution HELD pending the binding A/B protocol**; public head `596c72a0622824918be0dffbfe3e60b39b891cc3` (no commands run per PR body). Dated 2027-01-01 ~13:15 UTC addendum (exact artifact path/provenance in the OPT3 bullet above): **e4c-review GO** for LOCAL/UNPUBLISHED draft SHA-256 `3c1212d7…` (detached worktrees + remap sufficient; no git-archive required); independent **panel-tool-review NO-GO for ADVANCE pin certification** pending same-toolchain duplicate-root A/B evidence or a fixed raw-flag harness recipe. **Pins NOT certified; recipe NOT fully execution-ready; not evidence** |

*Scope note (completeness):* the table lists all open candidate/proposal PRs (verified via `gh pr list` 2027-01-01 at main `8ee3f86`); the remaining open PRs at this head are process/infrastructure/pre-registration items outside that scope, named so nothing is hidden: **#4** (UCI `go infinite` bestmove-hold fix — engine-code PR), **#9** (E6-b2 PAIR=29-only fallback under amended panel A6 — F9 records it as fallback only under the amended panel), **#12** (one-shot sealed-panel pre-registration — **LAUNCH STOPPED** pending V4 aggregate overlap + paired-SE calibration per the unmerged master drafts; V3 MUST NOT BE USED for launch; still OPEN). Merged since the last refresh and therefore no longer open: **#35** (`f77bb26424ea10a25b3f051d5a88624cf7241f22` — R1 card, docs-only proposal record, NOT admitted), **#38** (`8ee3f8699ffd57cddaf20d36ad1defac3ad3977b` — TT Upper card, docs-only proposal record, NOT admitted), plus earlier **#29** (`0c7da0d…`), **#36** (`c19ce26…` — this doc), **#37** (`2a07daf…` — tooling, production calibration UNRUN). The eighth-pass refresh rewrote branch `paper-status-update` onto main `8ee3f86` as ONE commit; the ninth pass is a NORMAL fast-forward status-only addendum on top of the eighth-pass head `a0dbd0213693b3b1a99f90597b168a62d01b4910` (PR #39).

**Ledger/plot state:** `experiments/metrics.csv` **unchanged through the
PR #36/#29/#37/#35/#38 merges and this refresh** (sha256
`1b888b188b2ddd0ce1c3e0f60746857d77b974622466ffd68dfdf558b0aa11ba`, re-verified
on main `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b`) — the PR #23 paper plots
remain valid as built; `experiments/paper/series.csv` unchanged (227 lines =
226 rows + header); `experiments.jsonl` unchanged at 70 append-only objects.
**No metrics or experiment results changed in this refresh.** Known ledger gaps
tracked as open items: O-15 (panel LAUNCH STOPPED), O-16 (E5-a2/a3 results in
main docs via PR #15 but not in metrics.csv), O-1…O-4/O-7/O-8/O-11
(attribution/date/hygiene items, `CORRECTIONS.md` §3).

---

## Sources

**Merged public docs (main `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b`):** `PLAN.md` (HL definition, loops, ship
rule) · `Readme.md` (binding philosophy, license) · `METRICS.md` (canonical
panel, protocol rules, schema, paper-figure toolchain) · `BASELINE_E3.md`
§1/§3 (measurement standards, contention rule, pre-registration pattern;
~450 Elo inversion note) · `BASELINE_E4.md` §A4/A5 · `BASELINE_E5.md`
(asserted static SE floor) · `BASELINE_E6.md` §A6 · `BASELINE_E8.md` rev 5 ·
`FRESH_HOLDOUT_PROTOCOL.md` · `PAPER_NOTES.md` (findings F1–F9, panel,
paper-series addendum, status snapshots) · `CORRECTIONS.md` (C-01…C-40, open
items O-1…O-16) · `EXPERIMENTS.md` · `ANALYSIS.md` + `games/README.md` +
`REGENERATED_REPORT.md` (loss analysis, game_09 caveat, post-hoc hypotheses) ·
`analysis/bench/ANOMALIES.md` rev 3 · `experiments/metrics.csv` +
`experiments.jsonl` (ledger) · `experiments/paper/series.csv` + PR #23 tools ·
`experiments/e9/outpost-card.md` (PR #29 `0c7da0d8798dc2fba91c19ba9ef084113e476387`,
docs-only proposal record — still NOT APPROVED/NO CODE) · PR #37 tooling
`2a07daf9f1e8a1a405f179423b2be3caf48e41f5` (`tools/paired_se_calibrate.py`,
`tools/run_calibration_production.py`, `PRE-REGISTRATION.md` + synthetic tests;
NO REAL RUN — production calibration UNRUN) · this doc via PR #36
`c19ce26739556f589522caadf3f4e233ad8d7704` · `PROPOSAL_R1_QUEENLESS_ROOK_ENDGAME.md`
(PR #35 `f77bb26424ea10a25b3f051d5a88624cf7241f22`, docs-only proposal record — NOT admitted) ·
`experiments/e10/tt-upper-bestmove-card.md` (PR #38 `8ee3f8699ffd57cddaf20d36ad1defac3ad3977b`,
docs-only proposal record — NOT admitted, still PROPOSAL / NOT APPROVED / NO CODE).

**Unmerged final master drafts (cited as drafts only — NOT launch-approved
until PR #12 lands; PR #12 OPEN):** `/Users/thibaut/ws/morue-master/HELDOUT_PANEL_2027-01-01.md`
and `/Users/thibaut/ws/morue-master/HELDOUT_PANEL_AMENDMENT_A7.md` (master
worktree, branch `master-hl`) — panel candidate set/hashes, LAUNCH STOPPED
status, V3-historical/MUST-NOT-BE-USED, V4-pending, A7.2 multiplicity
(one-family Holm α=0.05, denominators 5/4/3, e6b2 no-alpha fallback), A7.3
SE-scaled zones + paired-SE calibration (SD₀/SD★/floors/JSON pin/
transportability), A7.4 fresh-sizing recomputation, A7.6/A7.7 preconditions
and launcher safeguards.

**Instructions/status (not file-citable measurements):** project-owner and
master/panel-stats instructions 2027-01-01 (time budgets, jobs≤2/exclusive
gates, LAUNCH STOPPED ruling, V3-must-not-be-used ruling, public single-MAE
measured SE ~0.8332 cp, PR statuses via `gh`).

*Prepared by the progress-tracker/paper-prep role. Documentation only — no
engines run, no sealed data accessed, no results invented. Every number above
is traceable to the cited file.*
