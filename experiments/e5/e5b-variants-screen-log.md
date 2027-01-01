# E5-b variants — pookie static-MAE dev screen (e5-b2 / e5-b3) + per-variant verdicts

- Date: 2027-01-01 (session date). Screens run **on pookie** (tibo@192.168.1.122) under an explicit master CPU token for **deterministic static screens only** (pookie free, load < 1 after part3). No search_eval, no movetime, no matches, no sealed heldout, no other branches — token scope respected; token expired after the two screens.
- Method: sequential, unique detached worktrees `~/ws/token-e5-b2` (origin/e5-b2 @ `3b6f533`) and `~/ws/token-e5-b3` (origin/e5-b3 @ `f3036f1`) on pookie; each built with `CARGO_BUILD_JOBS=2 ~/.cargo/bin/cargo build --release`, then `~/venv/bin/python ~/static_mae_precise.py --engine <binary> --tsv ~/data/sample_dev.tsv --jobs 4`. Raw outputs preserved at pookie `/tmp/token-e5-b2-screen.log` and `/tmp/token-e5-b3-screen.log`.
- Dataset: `~/data/sample_dev.tsv`, n=46,553, md5 `c69bf2733da4ad8d5a10c79da6a4b978` (verified this session — the canonical dev set; identical md5 to the local Mac copy `/tmp/sample_dev.tsv`).
- Process check before starting: pookie had **zero** match.py/moruesec/search_eval/static_mae processes; the Mac had unrelated processes belonging to another agent (morue-opt2 bench_ab) — none started by this worker, none touched.
- Canonical main reference (master-provided, `static_mae_precise.py` 6-decimal format): full **138.613237** / equal **107.304463** / 100–500 **216.371212** / ≥500 **515.758142** / ≥20pc **122.018990** / 10–19 **140.371551** / <10 eg **158.429500** / rho **0.299540** / sign **0.759565**. Cross-check: the Mac reference binary (`morue-main-ref/moruesec`) reproduced this panel to the decimal on the identical-md5 local dataset earlier this session (rounded format), so local and pookie panels are directly comparable.
- Pre-registered E5-b family targets (FIXED, no post-hoc amendment): equal bucket (|label|<100) MAE **−3% or more** (≤ 104.085329); full dev within **+0.5%** (≤ 139.306303); endgame bucket no regression **> +2%** (≤ 161.598090). Guard bands used for the honesty check (E7/E7b conventions): no standard bucket regresses > +2%; Spearman within **−0.005** (≥ 0.294540); sign within **−0.003** (≥ 0.756565).

## 1. Exact screen results (6 decimals, n=46,553/46,553 both)

| metric | canonical main | **e5-b2** (OCB gene 50) | Δ | **e5-b3** (zeroing-only ablation) | Δ |
|---|---|---|---|---|---|
| full dev | 138.613237 | **136.645737** | **−1.967500 (−1.42%)** | **137.584968** | **−1.028269 (−0.74%)** |
| equal \|label\|<100 (target) | 107.304463 | **104.926081** | **−2.378382 (−2.22%)** | **106.074561** | **−1.229902 (−1.15%)** |
| 100–500 | 216.371212 | 216.481602 | +0.110390 (+0.05%) | 216.371212 | **0.000000 (exact)** |
| ≥500 decisive | 515.758142 | 515.932471 | +0.174329 (+0.03%) | 515.758142 | **0.000000 (exact)** |
| ≥20 pieces | 122.018990 | 122.018990 | **0.000000 (exact)** | 122.018990 | **0.000000 (exact)** |
| 10–19 pieces | 140.371551 | 139.439150 | −0.932401 (−0.66%) | 140.371551 | **0.000000 (exact)** |
| <10 endgame | 158.429500 | **152.160081** | **−6.269419 (−3.96%)** | **154.387876** | **−4.041624 (−2.55%)** |
| Spearman rho | 0.299540 | 0.299010 | −0.000530 | 0.299993 | **+0.000453** |
| sign agreement | 0.759565 | 0.759565 | **0.000000 (exact)** | 0.759565 | **0.000000 (exact)** |

Pipeline sanity (exact zeros): e5-b3's 100–500 / ≥500 / ≥20pc / 10–19 buckets are **bit-identical** to canonical — the zeroing signatures (wrong-bishop, KBvK/KNvK/KNNvK) fire **only** inside the <10-piece endgame bucket, never in middlegame/decisive buckets. e5-b2's ≥20pc bucket is likewise bit-identical (no E5-b signature fires with ≥20 pieces). Sign agreement is exactly unchanged for both variants (scales shrink magnitude toward 0 without flipping signs on decisive-labeled positions). These exact zeros validate both the screens and the signature scoping.

## 2. Per-variant verdicts

### e5-b2 (OCB_SCALE 32→50; wrong-bishop 0, lone-minor 0, RvM 64 unchanged; MAJOR-1 gate retained) — **FAIL on the pre-registered target; all guard bands pass**

- Equal bucket **−2.22% vs the pre-registered −3% target → FAIL** (104.926081 vs required ≤ 104.085329; short by 0.84 cp). Full dev −1.42% (within +0.5% band, good direction) ✓; endgame −3.96% (no regression) ✓; worst bucket regression +0.05% (100–500, within +2%) ✓; rho −0.000530 (within −0.005) ✓; sign exactly flat ✓.
- **Honest target assessment:** the variant's goal — "raise the OCB gene 32→50 to push the equal bucket past −3%" — is **refuted by the data**. Gene 50 is marginally *worse* than gene 32 on every improved bucket (round-1 e5-b @ gene 32, as previously reported rounded: full −1.5%, equal −2.3%, eg −4.1% vs b2's −1.42% / −2.22% / −3.96%; round-1 numbers are rounded to 0.1 cp, so the ~0.1–0.3 cp differences are near rounding noise, but the direction is unambiguous). The equal bucket wants *more* drawish shrinkage, not less — but more shrinkage increases the win-flattening exposure the reviewer flagged (MAJOR-1 family), so the OCB gene is not a free lever in either direction. Per protocol the bar is not amended: **e5-b2 does not meet its pre-registered target and should not be merged on target grounds.** It remains a guard-passing improvement candidate (full −1.42%, eg −3.96%, no bucket regression, rho/sign within bands) — dominated by the original e5-b @ gene 32.

### e5-b3 (ablation: only theoretical-draw zeroing signatures active — KBvK/KNvK/KNNvK→0, wrong-bishop+RP→0; OCB_SCALE = ROOK_VS_MINOR_SCALE = 128 identity) — **ablation question ANSWERED; as a standalone candidate, FAIL on the target**

- As a candidate: equal **−1.15%** → FAIL vs −3%; full −0.74% ✓ band; endgame −2.55% ✓; all other buckets **exactly** canonical; rho **+0.000453** (improves); sign exactly flat.
- **Ablation answer (its actual purpose):** the zeroing signatures alone retain **−0.74% full / −1.15% equal / −2.55% endgame** — roughly **half** of the full e5-b round-1 gain (rounded: −1.5% / −2.3% / −4.1%). Therefore the gain is **not metric-only**: the OCB + rook-vs-minor scaling (search-visible signatures) contributes the other ~half (−0.7pp full, −1.1pp equal, −1.5pp endgame, using the rounded round-1 numbers — caveat: an exact gene-32 re-screen was not run under this token, so the split is approximate at the 0.1 cp level). Caveat 2: b3 bundles four zeroing signatures; per reviewer MINOR-1 only KBvK/KNvK zeroing is search-invisible (rule-based draw detection fires first), while wrong-bishop and KNNvK zeroing are search-visible — so b3's −0.74% is itself a mix of metric-only and search-visible movement; a finer per-signature split was not run under this token.

## 3. Batch conclusion (honest, no merge recommended here)

- **Neither variant meets the pre-registered equal-bucket −3% target** (−2.22% and −1.15%); the original e5-b @ gene 32 remains the closest (−2.3% rounded, round 1). Per the fixed protocol, this batch produces **no target-passing candidate** — do not merge on target grounds.
- All measured variants pass every guard band with consistent improvement (full dev −0.74%..−1.42%, endgame −2.55%..−3.96%, no bucket regression > +0.05%, rho within −0.0005 or better, sign exactly flat) — if the master's keep rule for this family is the E7-style "guards pass + consistent improvement" rather than the strict E5-b target, the decision and any gene choice (32 vs 50) belong to the master; the data slightly favor gene 32 over 50.
- The ablation establishes the gain is **~half zeroing signatures, ~half OCB/RvM scaling** — not metric-only — with the caveats in §2.
- Unexplored lever (for the master to pre-register, not done here): the equal bucket responds to *more* drawish shrinkage; a lower OCB gene with the MAJOR-1 imminent-promotion gate retained is the untested direction, at the cost of wider win-flattening exposure. Any such retry needs its own pre-registration.

## 4. Scope record (token compliance)

- Ran: exactly two deterministic static screens (e5-b2, e5-b3), sequential, pookie, `--jobs 4`, dev set only.
- Not run (per token): search_eval, movetime gates, matches/self-play, sealed heldout, any other branch, any Mac-side engine execution (Mac remained under the CPU emergency throttle; the previously built Mac temp worktrees `morue-screen-b2`/`morue-screen-b3` were left idle and unused).
- Pookie worktrees `~/ws/token-e5-b2` / `~/ws/token-e5-b3` left in place for inspection; raw screen logs at pookie `/tmp/token-e5-b{2,3}-screen.log`.
- Merge hazards if any E5-b variant is ever combined (from the E5-b review + this session's coordination): the scale must wrap the **final** total; `chebyshev` is defined independently in the e5-b diff **and** in e7 (PR #8) — dedup at merge; e7 also introduces `PHASE_TAPER_CAP`/`tapered_value` where main has `KING_TAPER_CAP`.
