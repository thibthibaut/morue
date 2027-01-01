#!/usr/bin/env python3
"""paper_series.py — emit the paper's consistent time series from experiments/metrics.csv.

Reads the ledger (schema: METRICS.md "metrics.csv schema (as built)") and produces:

  1. MAE time series   — static_mae_dev* and search_mae* rows per experiment/date
  2. Winrate vs SF level — gate_*/timecurve_*/ratingcurve_* rows (vs SF UCI_Elo
     levels 1320/1800/2500/3000/full) and fastgate_* rows (engine-vs-engine),
     candidate arm and reference arm (_mainref rows) side by side
  3. --check           — ledger hygiene report (field counts, non-numeric values,
                         duplicate keys, rows whose notes lack a source citation)

Conventions (METRICS.md / CORRECTIONS.md):
  - gate/fastgate `value` = CANDIDATE arm winrate (%); the reference arm lives in
    notes ("vs main X%") or in a companion `<metric>_mainref` row (arm=reference).
  - tools/fastgate.sh prints the A arm's score; when A=reference the candidate
    value stored in the ledger is the complement (100 - printed).
  - non-numeric legacy values (`pending`, ranges like `1.7-2.9x`, verdicts, `-`)
    are skipped (and listed by --check); notes fields may be RFC-4180 quoted.
  - `pending` rows are superseded by later numeric rows for the same key; the
    numeric row is the one emitted.

Usage (from the repo root; no engine execution — pure file parsing):
  python3 tools/paper_series.py                    # all series, CSV to stdout
  python3 tools/paper_series.py --format md        # Markdown tables
  python3 tools/paper_series.py --series mae       # only the MAE series
  python3 tools/paper_series.py --series winrate  # only winrate vs SF level
  python3 tools/paper_series.py --check            # hygiene report only
  python3 tools/paper_series.py --csv experiments/metrics.csv

Stdlib only. Safe to run under CPU throttles (no subprocess, no engine).
"""
import argparse
import csv
import re
import sys
from collections import defaultdict

LEVEL_RE = re.compile(r"sf(\d+|full)")
GATE_RE = re.compile(r"^(gate|fastgate|timecurve|ratingcurve)")
# experiments whose rows ARE the reference/main line (not a candidate arm)
REFERENCE_EXPERIMENTS = {"main-pre-E3", "main-reference", "pre-H1-slowloop-baseline",
                         "post-H1", "E0-baseline", "philosophy-allocation"}


def load_rows(path):
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            rows.append(r)
    return rows


def numeric(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def level_of(metric):
    if metric.startswith("fastgate"):
        return "vs-reference-engine"
    if "pooled" in metric or "combined" in metric:
        return "pooled(1800+2500)"
    m = LEVEL_RE.search(metric)
    if m:
        return m.group(1)
    return "?"


def arm_of(metric, experiment):
    if metric.endswith("_mainref") or experiment in REFERENCE_EXPERIMENTS:
        return "reference"
    return "candidate"


def series_mae(rows):
    out = []
    seen = set()
    for r in rows:
        m = r["metric"]
        if not (m.startswith("static_mae_dev") or m.startswith("search_mae")):
            continue
        v = numeric(r["value"])
        if v is None:
            continue
        key = (r["experiment"], m, v)  # dedupe identical re-measurements (e.g. derived vs fresh run)
        if key in seen:
            continue
        seen.add(key)
        out.append((r["date"], r["experiment"], m, v, r["protocol"], r["conditions"]))
    out.sort(key=lambda t: (t[0], t[1], t[2]))
    return out


def series_winrate(rows):
    out = []
    for r in rows:
        m = r["metric"]
        if not GATE_RE.match(m):
            continue
        v = numeric(r["value"])
        if v is None:
            continue
        out.append((r["date"], r["experiment"], m, level_of(m), arm_of(m, r["experiment"]), v,
                     r["protocol"], r["conditions"]))
    out.sort(key=lambda t: (t[0], t[1], t[3], t[4]))
    return out


def emit_csv(header, rows):
    w = csv.writer(sys.stdout)
    w.writerow(header)
    w.writerows(rows)


def emit_md(header, rows):
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")


def check(rows, path):
    print(f"# ledger hygiene: {path}")
    print(f"rows: {len(rows)}")
    bad_fields = [i for i, r in enumerate(rows, 2)
                  if len([k for k in r.keys() if k is not None]) != 8 or None in r]
    print(f"rows with wrong field count: {len(bad_fields)} {bad_fields[:10]}")
    nonnum = [(r["experiment"], r["metric"], r["value"]) for r in rows
              if numeric(r["value"]) is None]
    print(f"non-numeric values (skipped by series): {len(nonnum)}")
    for e, m, v in nonnum:
        print(f"  - {e} / {m} = {v!r}")
    keys = defaultdict(list)
    for r in rows:
        keys[(r["experiment"], r["metric"], r["protocol"])].append(r["date"])
    dups = {k: v for k, v in keys.items() if len(v) > 1}
    print(f"duplicate (experiment, metric, protocol) keys: {len(dups)}")
    for k, v in dups.items():
        print(f"  - {k} dates={v}")
    cite_re = re.compile(r"(\.log|\.md|PR ?#|prescore|message|EXPERIMENTS|BASELINE|E6-LOG|E7-LOG)", re.I)
    nocite = [(r["experiment"], r["metric"]) for r in rows
              if not cite_re.search(r.get("notes") or "")]
    print(f"legacy rows whose notes lack a file citation (pre-convention): {len(nocite)}")
    for e, m in nocite[:20]:
        print(f"  - {e} / {m}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", default="experiments/metrics.csv")
    ap.add_argument("--format", choices=["csv", "md"], default="csv")
    ap.add_argument("--series", choices=["all", "mae", "winrate"], default="all")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    rows = load_rows(args.csv)
    if args.check:
        check(rows, args.csv)
        return 0

    emit = emit_md if args.format == "md" else emit_csv
    if args.series in ("all", "mae"):
        mae = series_mae(rows)
        if args.format == "md":
            print("## MAE time series (static dev + search)\n")
        emit(["date", "experiment", "metric", "value", "protocol", "conditions"], mae)
        if args.series == "all":
            print()
    if args.series in ("all", "winrate"):
        wr = series_winrate(rows)
        if args.format == "md":
            print("## Winrate vs SF level (candidate + reference arms)\n")
        emit(["date", "experiment", "metric", "level", "arm", "winrate_pct",
              "protocol", "conditions"], wr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
