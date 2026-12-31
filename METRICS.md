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
