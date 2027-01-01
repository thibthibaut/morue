# Canonical metric panel (for paper plots)

Every experiment reports the same core panel. All results live in
`experiments/metrics.csv` — one row per (experiment, metric), tidy
format, with **protocol columns** so history stays plottable across
protocol versions (TC changes, build-profile changes). Never overwrite
a row; append a new one with its protocol tag.

## The panel

| # | metric | tool / protocol | contention-immune? |
|---|---|---|---|
| 1 | `static_mae_dev` (cp) | `hl_measure.py mae --split dev`, full clean sample (46,553) | yes |
| 2 | `static_mae_heldout`, `static_spearman_heldout`, `static_sign_heldout` | sealed heldout set (11,694); main-agent spot-checks only | yes |
| 3 | `search_mae_200ms`, `search_spearman_200ms`, `search_sign_200ms`, `search_depth_mean_200ms` | `search_eval.py mae --limit 2000 --movetime 200`, first 2000 of sample_dev.tsv, reset-per-position (standard). Stateful experiments also report `--no-reset` auxiliary (tagged `search_*_200ms_noreset`) | no — exclusive pookie window |
| 4 | `gate_sf1800_200ms`, `gate_sf2500_200ms` (winrate) | `match.py`, 40 games book-exit paired (`book_exits20.fen`, games-per-fen 2, colors reversed) + Syzygy TB adjudication, movetime 200, vs SF19 `--opponent-elo`; **self-contained A/B**: fresh main reference blocks in the same session; report winrate + two-proportion z/p vs reference | no — exclusive pookie window |
| 5 | `bench_nodes_d8`, `bench_nps_100ms` | `search_eval.py bench --depth 8` (7-position suite) + nps @100ms | yes (depth-based) / no (nps) |

## Protocol tags (columns in metrics.csv)

- `tc`: movetime in ms for time-based metrics (200 = current standard;
  100/50/30 = legacy, kept for history).
- `build`: `release-default` (current) or e.g. `lto-thin-cgu1` —
  build-profile changes are protocol versions; re-baseline main when
  the build changes.
- `split`: dev / heldout / se2000 (first 2000 of dev) etc.
- `conditions`: `clean` (verified load, nothing else running) or
  `contested` (known CPU contention — flagged, treated as lower bound).

## Rules

1. Pre-register targets against this panel BEFORE seeing results
   (BASELINE_E3.md pattern); amendments are logged transparently.
2. Movetime-based metrics (3, 4, nps) only in exclusive pookie
   windows; verify `uptime` + `ps` before launching and interpreting.
3. Winrates are the reportable strength metric; SF UCI_Elo logistic
   inversions are ballparks only (scale proven uncalibrated:
   inversions of the same engine disagree by ~500 Elo across
   opponent levels).
4. Every merge to main appends its panel row(s) to metrics.csv in the
   same commit.

## metrics.csv schema (as built — documented 2027-01-01, correction pass)

The file's actual columns are:
`experiment,commit,date,metric,value,protocol,conditions,notes`
(one row per (experiment, metric, protocol); append new rows, never overwrite —
see rule 4 above and CORRECTIONS.md for the correction history).

- **experiment**: ledger ID (e.g. `E3-a-LMR`, `main-pre-E3`, `main-reference`,
  `pre-H1-slowloop-baseline`). **commit**: the measured source's hash when
  pinned by evidence (log HEAD stamp, PR #12 fixed hash, origin head verified
  against notes), otherwise the branch name (branch heads move — consult git
  history; see CORRECTIONS.md open item O-2).
- **date**: measurement date. Convention proposal (open item O-3): pookie-local
  date of the measurement; midnight-spanning campaigns are dated by completion.
- **value**: numeric where possible. **Gate and fastgate metrics record the
  CANDIDATE arm's winrate (%)**; the self-contained reference arm goes in notes
  (`vs main X%`) and, going forward, in a companion `<metric>_mainref` row.
  `tools/fastgate.sh` prints the **A arm's** score — when A=reference the
  candidate value is the complement (100 − printed). Legacy non-numeric values
  (`pending`, ranges like `1.7-2.9x`, verdicts, `-`) are retained for history;
  plotting tools skip them (`tools/paper_series.py`).
- **protocol**: free-text tag (e.g. `static-v1`, `tc200-se2000`,
  `tc200-se2000-noreset`, `tc200-bookexit`, `tc200-bookexit-80g`,
  `tc200-bookexit-combined`, `tc100-startpos`, `tc100-bookexit`,
  `depth8-bench`, `depth6-bench`, `depth7-bench-bestof5`, `depth5-fastgate-n100`,
  `fastgate-bookexit-n100`, `fastgate-endgame-n104`, `fastgate-combined-n204`).
  `static-v1-subsample-tuned` on the legacy E6-b row denotes "binary tuned on
  the 3000-position subsample, measured on full dev".
- **conditions**: `clean` (verified/exclusive-window pookie run), `contested`
  (known CPU contention — lower bound), `clean-local` (local Mac run;
  fixed-depth/static measurements are deterministic so load affects wall-clock
  only), `noisy-local` (wall-clock-sensitive local timing), `derived`, `-`.
- **notes**: free text; **must cite the source log/file for the number**.
  Fields containing commas are RFC-4180 double-quoted — always parse with a
  real CSV reader. `CORRECTION <id>` markers point to CORRECTIONS.md.
- **metric names**: panel metrics per the table above, plus bucket variants
  (`static_mae_dev_equal_bucket`, `static_mae_dev_endgame_bucket`,
  `static_mae_dev_100_500_bucket_local`), search variants (`*_noreset`),
  gate variants (`gate_ext_*`, `gate_pooled_*`, `gate_combined_*`, `*_mainref`),
  curve rows (`timecurve_*`, `ratingcurve_*`), fastgate rows (`fastgate_*`),
  local precise screens (`*_local`, 6-decimal values), and qualitative audit
  rows (`review_verdict`, `allocation_audit`).
- **build profile**: all rows are `release-default` (decision in EXPERIMENTS.md
  §Build-profile: LTO/target-cpu variants were a wash); there is no separate
  build column — build changes would be new protocol tags + a re-baseline.
- **precision**: pookie screens record values as logged (typically 1 decimal);
  master/prescore local screens record 6 decimals; notes state which. Rounded
  canonical values stay comparable across precisions.
- **plotting**: `tools/paper_series.py` reads this file and emits the paper's
  time series (static/search MAE over time; winrate vs SF level per experiment,
  candidate and reference arms) as CSV or Markdown — run from the repo root:
  `python3 tools/paper_series.py --format md` (see its header for options).
- **paper-figure toolchain** (PR #23, stdlib-only, two steps): 
  `tools/build_paper_series.py` classifies every ledger row INCLUDE/EXCLUDE
  with an explicit reason into `experiments/paper/series.csv` (protocol- and
  arm-separated; fixed-depth fastgates never mixed with @200ms movetime gates;
  candidate/reference arms always separate rows; pookie-clean 1dp,
  pookie-run precise 6dp (`static-v1-precise`), and local-precise (`clean-local`)
  static measurements are three separate series; a reference-only INCLUDE point
  gets a visible REFERENCE-ONLY caveat). Then `tools/plot_paper_series.py` emits
  the three SVG plots (`experiments/paper/plot_static_fulldev_mae.svg`,
  `plot_search_mae_200ms.svg`, `plot_winrate_vs_sf1800_sf2500.svg`) with an XML
  self-check on every output; intervals only where raw n exists (Wilson 95% for
  winrates; documented SE bands for MAE). Regenerate from the repo root:
  `python3 tools/build_paper_series.py && python3 tools/plot_paper_series.py`.
  The SVG "generated" footnote timestamp is reproducible via the
  `SOURCE_DATE_EPOCH` environment variable (integer epoch seconds; fixed default
  2027-01-01T00:00:00Z when unset), so regeneration is byte-identical. Markers
  are per-experiment measurements, not merge verdicts (verdicts live in
  `review_verdict` rows + `CORRECTIONS.md`).
