#!/usr/bin/env python3
"""plot_paper_series.py — stdlib-only SVG plots for the HL paper series.

Reads experiments/paper/series.csv (built by tools/build_paper_series.py from
the corrected experiments/metrics.csv on main) and emits three SVG plots:

  * plot_static_fulldev_mae.svg      — static full-dev MAE (primary eval metric)
  * plot_search_mae_200ms.svg        — search-eval MAE @200ms (medium loop)
  * plot_winrate_vs_sf1800_sf2500.svg — winrate vs SF1800 / SF2500 (@200ms gates)

Protocol separation (enforced, see PAPER_NOTES.md addendum):
  * only INCLUDE rows are plotted; EXCLUDE rows never reach a plot;
  * fixed-depth fastgate rows never enter the winrate plot (metric+protocol guard);
  * candidate and reference arms are separate series (arm column), never mixed;
  * pookie-clean and local-precise static rows are separate series;
  * first-gate (n=40) and extended (n=80) campaigns are separate series.

Sample sizes and intervals appear ONLY where raw n exists in series.csv:
  * winrate rows: Wilson 95% interval computed from the recorded n;
  * static full-dev rows (n=46,553): documented SE band +/-0.5 cp (BASELINE_E5.md);
  * search @200ms rows (n=2,000): documented SE 2-3 cp, upper bound +/-3 cp drawn
    (BASELINE_E4.md section A4);
  * rows without a recorded n get no interval.

Points are per-experiment measurements: markers only, no interpolation lines
between distinct variants. Markers are NOT merge verdicts (verdicts live in
metrics.csv review_verdict rows + CORRECTIONS.md). Stdlib only; no engine
execution, no network.

Reproducibility: the "generated" footnote timestamp comes from the
SOURCE_DATE_EPOCH environment variable (integer epoch seconds) when set, else
a fixed default (2027-01-01T00:00:00Z) — regeneration is byte-identical.

Usage: python3 tools/plot_paper_series.py [--series experiments/paper/series.csv]
                                           [--out-dir experiments/paper]
"""
import argparse
import csv
import math
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# ---------------------------------------------------------------- palette ---
COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd",
          "#ff7f0e", "#8c564b", "#e377c2", "#17becf"]
SHAPES = ["circle", "square", "triangle", "diamond", "cross", "plus"]

GATE_METRICS = {"gate_sf1800_200ms", "gate_sf2500_200ms",
                "gate_ext_sf1800_200ms", "gate_ext_sf2500_200ms"}
STATIC_METRICS = {"static_mae_dev", "static_mae_dev_local"}
SEARCH_METRIC = "search_mae_200ms"

STATIC_SE = 0.5    # documented SE over n=46,553 (BASELINE_E5.md)
STATIC_SE_SRC = "documented SE +/-0.5 cp over n=46,553 (BASELINE_E5.md)"
SEARCH_SE = 3.0    # documented SE 2-3 cp over n=2,000; upper bound drawn (BASELINE_E4.md A4)
SEARCH_SE_SRC = "documented SE 2-3 cp over n=2,000, upper bound drawn (BASELINE_E4.md section A4)"

# Reproducible generation timestamp: SOURCE_DATE_EPOCH (integer epoch seconds)
# if set in the environment, else this fixed default (2027-01-01T00:00:00Z).
# Regeneration is byte-identical across runs and machines.
DEFAULT_SOURCE_DATE_EPOCH = 1798761600  # 2027-01-01T00:00:00Z


def generation_timestamp():
    raw = os.environ.get("SOURCE_DATE_EPOCH")
    if raw is not None and raw.strip() != "":
        try:
            epoch = int(raw)
        except ValueError:
            raise SystemExit(f"SOURCE_DATE_EPOCH must be integer epoch seconds, got {raw!r}")
    else:
        epoch = DEFAULT_SOURCE_DATE_EPOCH
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


def wilson95(p, n):
    """Wilson score interval for a proportion p (0..1) with n trials."""
    z = 1.959964
    n = float(n)
    if n <= 0:
        return None
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def load_series(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["reason"].startswith("INCLUDE")]
    return rows


def family_of(row):
    m = row["metric"]
    if m in STATIC_METRICS:
        return "static"
    if m == SEARCH_METRIC:
        return "search"
    if m in GATE_METRICS:
        # protocol guard: winrate family accepts only @200ms movetime gate protocols
        if not row["protocol"].startswith("gate-200ms"):
            raise ValueError(f"protocol separation violation: {row}")
        return "winrate"
    raise ValueError(f"unplottable INCLUDE row: {row}")


def series_key(row, family):
    if family == "static":
        return row["protocol"].split(" (")[0]          # pookie vs local
    if family == "search":
        return row["protocol"].split(" (")[0]
    # winrate: (level, arm, campaign)
    level = "SF1800" if "1800" in row["metric"] else "SF2500"
    campaign = "extended n=80" if "extended-80g" in row["protocol"] else "first gate n=40"
    return (level, row["arm"], campaign)


def interval_for(row, family):
    """Return (lo, hi, label) in value units, or None when raw n is absent."""
    n_raw = row["n"].strip()
    if not n_raw:
        return None
    try:
        n = int(n_raw)
    except ValueError:
        return None
    v = float(row["value"])
    if family == "winrate":
        w = wilson95(v / 100.0, n)
        if w is None:
            return None
        return w[0] * 100.0, w[1] * 100.0, f"Wilson 95% (n={n})"
    if family == "static" and n == 46553:
        return v - STATIC_SE, v + STATIC_SE, STATIC_SE_SRC
    if family == "search" and n == 2000:
        return v - SEARCH_SE, v + SEARCH_SE, SEARCH_SE_SRC
    return None


# ------------------------------------------------------------- svg helpers ---
def marker_svg(shape, cx, cy, size, color):
    s = size
    if shape == "circle":
        return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{s/2:.1f}" fill="{color}" stroke="#222" stroke-width="0.8"/>'
    if shape == "square":
        return (f'<rect x="{cx-s/2:.1f}" y="{cy-s/2:.1f}" width="{s:.1f}" height="{s:.1f}" '
                f'fill="{color}" stroke="#222" stroke-width="0.8"/>')
    if shape == "triangle":
        pts = f"{cx:.1f},{cy-s/2:.1f} {cx-s/2:.1f},{cy+s/2:.1f} {cx+s/2:.1f},{cy+s/2:.1f}"
        return f'<polygon points="{pts}" fill="{color}" stroke="#222" stroke-width="0.8"/>'
    if shape == "diamond":
        pts = f"{cx:.1f},{cy-s/2:.1f} {cx+s/2:.1f},{cy:.1f} {cx:.1f},{cy+s/2:.1f} {cx-s/2:.1f},{cy:.1f}"
        return f'<polygon points="{pts}" fill="{color}" stroke="#222" stroke-width="0.8"/>'
    if shape == "cross":
        return (f'<line x1="{cx-s/2:.1f}" y1="{cy-s/2:.1f}" x2="{cx+s/2:.1f}" y2="{cy+s/2:.1f}" stroke="{color}" stroke-width="2.4"/>'
                f'<line x1="{cx-s/2:.1f}" y1="{cy+s/2:.1f}" x2="{cx+s/2:.1f}" y2="{cy-s/2:.1f}" stroke="{color}" stroke-width="2.4"/>')
    # plus
    return (f'<line x1="{cx-s/2:.1f}" y1="{cy:.1f}" x2="{cx+s/2:.1f}" y2="{cy:.1f}" stroke="{color}" stroke-width="2.4"/>'
            f'<line x1="{cx:.1f}" y1="{cy-s/2:.1f}" x2="{cx:.1f}" y2="{cy+s/2:.1f}" stroke="{color}" stroke-width="2.4"/>')


def render_panel(elems, x0, y0, w, h, cats, series, ymin, ymax, ylabel, title,
                 ref_line=None, ref_label=""):
    """Render one panel; series = list of dicts {key,label,color,shape,points:[{x_cat,value,lo,hi}]}."""
    left, right, top, bottom = x0 + 70, x0 + w - 20, y0 + 46, y0 + h - 118
    pw, ph = right - left, bottom - top

    def X(i):
        return left + (pw * (i + 0.5) / max(1, len(cats)))

    def Y(v):
        return bottom - (v - ymin) / (ymax - ymin) * ph

    e = elems
    e.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#ffffff" stroke="#cccccc"/>')
    e.append(f'<text x="{x0 + w/2:.0f}" y="{y0 + 24}" text-anchor="middle" font-size="15" font-weight="bold">{esc(title)}</text>')
    # gridlines + y ticks
    for i in range(6):
        v = ymin + (ymax - ymin) * i / 5.0
        y = Y(v)
        e.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e8e8e8"/>')
        e.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#444">{v:.0f}</text>')
    e.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#333"/>')
    e.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#333"/>')
    e.append(f'<text x="{left - 52}" y="{(top+bottom)/2:.0f}" text-anchor="middle" font-size="12" fill="#333" '
             f'transform="rotate(-90 {left-52} {(top+bottom)/2:.0f})">{esc(ylabel)}</text>')
    # reference line
    if ref_line is not None:
        y = Y(ref_line)
        e.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#888" stroke-dasharray="6 4"/>')
        e.append(f'<text x="{right-4}" y="{y-5:.1f}" text-anchor="end" font-size="10" fill="#666">{esc(ref_label)}</text>')
    # x categories
    for i, c in enumerate(cats):
        x = X(i)
        e.append(f'<line x1="{x:.1f}" y1="{bottom}" x2="{x:.1f}" y2="{bottom+5}" stroke="#333"/>')
        e.append(f'<text x="{x:.1f}" y="{bottom+16}" text-anchor="end" font-size="10.5" fill="#333" '
                 f'transform="rotate(-38 {x:.1f} {bottom+16})">{esc(c)}</text>')
    # series points + error bars (markers only; no interpolation between variants)
    for s in series:
        for p in s["points"]:
            if p["cat"] not in cats:
                continue
            x = X(cats.index(p["cat"]))
            y = Y(p["value"])
            if p.get("lo") is not None:
                ylo, yhi = Y(p["lo"]), Y(p["hi"])
                e.append(f'<line x1="{x:.1f}" y1="{ylo:.1f}" x2="{x:.1f}" y2="{yhi:.1f}" stroke="{s["color"]}" stroke-width="1.4"/>')
                e.append(f'<line x1="{x-4:.1f}" y1="{ylo:.1f}" x2="{x+4:.1f}" y2="{ylo:.1f}" stroke="{s["color"]}" stroke-width="1.4"/>')
                e.append(f'<line x1="{x-4:.1f}" y1="{yhi:.1f}" x2="{x+4:.1f}" y2="{yhi:.1f}" stroke="{s["color"]}" stroke-width="1.4"/>')
            e.append(marker_svg(s["shape"], x, y, 9, s["color"]))
    return elems


def legend_svg(elems, x, y, series, width=330):
    e = elems
    h = 22 + 20 * len(series)
    e.append(f'<rect x="{x}" y="{y}" width="{width}" height="{h}" fill="#fafafa" stroke="#cccccc"/>')
    e.append(f'<text x="{x+10}" y="{y+16}" font-size="12" font-weight="bold">series (protocol/arm-separated)</text>')
    for i, s in enumerate(series):
        yy = y + 36 + 20 * i
        e.append(marker_svg(s["shape"], x + 20, yy - 4, 9, s["color"]))
        e.append(f'<text x="{x+36}" y="{yy}" font-size="11">{esc(s["label"])}</text>')
    return h


def footnote_svg(elems, x, y, lines, width=1100):
    e = elems
    for i, ln in enumerate(lines):
        e.append(f'<text x="{x}" y="{y + 15*i}" font-size="10" fill="#555">{esc(ln)}</text>')


def style_assign(keys):
    """Deterministic color/shape per series key."""
    out = {}
    for i, k in enumerate(sorted(keys, key=str)):
        out[k] = (COLORS[i % len(COLORS)], SHAPES[i % len(SHAPES)])
    return out


def build_plot(rows, family, out_path, title, subtitle, ylabel, ref_exp=None, ref_label=""):
    fam_rows = [r for r in rows if family_of(r) == family]
    if not fam_rows:
        print(f"no INCLUDE rows for family {family}; skipping {out_path}")
        return None
    # x categories: experiments sorted by (date, name)
    cats = sorted({r["experiment"] for r in fam_rows},
                  key=lambda e: (min(r["date"] for r in fam_rows if r["experiment"] == e), e))
    # group into series
    groups = {}
    for r in fam_rows:
        k = series_key(r, family)
        groups.setdefault(k, []).append(r)
    styles = style_assign(groups.keys())
    series = []
    n_intervals = 0
    for k, rs in groups.items():
        color, shape = styles[k]
        if family == "winrate":
            level, arm, campaign = k
            label = f"{level} {arm} arm, {campaign}"
        else:
            label = k.replace("static-fulldev-", "static full-dev ") .replace("search-200ms-se2000", "search MAE @200ms (n=2,000)")
        pts = []
        for r in rs:
            iv = interval_for(r, family)
            if iv:
                n_intervals += 1
            pts.append({"cat": r["experiment"], "value": float(r["value"]),
                        "lo": iv[0] if iv else None, "hi": iv[1] if iv else None})
        series.append({"key": k, "label": label, "color": color, "shape": shape, "points": pts})
    # y range
    vals = [float(r["value"]) for r in fam_rows]
    los = [p["lo"] for s in series for p in s["points"] if p["lo"] is not None]
    his = [p["hi"] for s in series for p in s["points"] if p["hi"] is not None]
    lo = min(vals + los) if los else min(vals)
    hi = max(vals + his) if his else max(vals)
    if family == "winrate":
        ymin, ymax = 0.0, 100.0
    else:
        pad = (hi - lo) * 0.12 or 1.0
        ymin, ymax = lo - pad, hi + pad
    # reference line value
    ref_val = None
    if ref_exp:
        for r in fam_rows:
            if r["experiment"] == ref_exp:
                ref_val = float(r["value"])
                break

    if family == "winrate":
        panel_h = 430
        foot = [
            "Winrate vs SF19 UCI_Elo 1800/2500, @200ms movetime book-exit paired gates with Syzygy TB adjudication (self-contained same-session A/B).",
            "Arms are separate series and never mixed; fixed-depth fastgate rows are EXCLUDED from this plot (protocol separation, see series.csv reasons).",
            "Intervals: Wilson 95% computed only where raw n is recorded in series.csv (row notes / protocol tag / protocol documentation); no interval where n is absent.",
            "Reference arm = fresh main reference block in the same session (observed same-session main-reference @1800 range 49.4-55.6% across ledger gate sessions; PAPER_NOTES.md F3). Markers only: no interpolation between distinct variants.",
            "Markers are per-experiment measurements, NOT merge verdicts — merge/park/reject decisions live in metrics.csv review_verdict rows + CORRECTIONS.md; reference-arm markers are same-session main reference blocks, not evidence of candidate strength.",
            f"Source: {os.path.basename(CURRENT_SERIES)} (INCLUDE rows only) · generated {generation_timestamp()} · stdlib-only tools/plot_paper_series.py",
        ]
        all_series = series
        legend_h = 22 + 20 * len(all_series)
        W = 1280
        H = 60 + panel_h + 16 + legend_h + 14 + 15 * len(foot) + 24
        elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Helvetica, Arial, sans-serif">']
        elems.append(f'<text x="{W/2}" y="26" text-anchor="middle" font-size="17" font-weight="bold">{esc(title)}</text>')
        elems.append(f'<text x="{W/2}" y="44" text-anchor="middle" font-size="11.5" fill="#555">{esc(subtitle)}</text>')
        panels = {}
        for s in series:
            level = s["key"][0]
            panels.setdefault(level, []).append(s)
        panel_w = (W - 60) / 2
        for pi, level in enumerate(["SF1800", "SF2500"]):
            ps = panels.get(level, [])
            pcats = sorted({p["cat"] for s in ps for p in s["points"]},
                           key=lambda e: (min(r["date"] for r in fam_rows if r["experiment"] == e), e))
            render_panel(elems, 30 + pi * (panel_w + 10), 60, panel_w, panel_h, pcats, ps,
                         ymin, ymax, "winrate (%)", f"vs {level} — @200ms movetime gates only",
                         ref_line=50.0, ref_label="50% break-even")
        legend_y = 60 + panel_h + 16
        legend_svg(elems, 30, legend_y, all_series, width=W - 60)
        footnote_svg(elems, 30, legend_y + legend_h + 14, foot)
    else:
        panel_h = 460
        if family == "static":
            foot = [
                "Primary eval-quality metric: static full-dev MAE vs lichess cloud-eval labels on the fixed canonical dev sample (n=46,553, md5 c69bf273…), identical positions for every variant.",
                "Pookie-clean and local-precise (6dp) measurements are separate series and never averaged; sealed heldout rows are excluded (no sealed data in the paper series).",
                f"Intervals: {STATIC_SE_SRC}; drawn only where raw n is recorded. Markers only: no interpolation between distinct variants.",
                "Markers are per-experiment measurements, NOT merge verdicts — merge/park/reject decisions live in metrics.csv review_verdict rows + CORRECTIONS.md.",
                f"Source: {os.path.basename(CURRENT_SERIES)} (INCLUDE rows only) · generated {generation_timestamp()} · stdlib-only tools/plot_paper_series.py",
            ]
        else:
            foot = [
                "Medium-loop metric: search-eval MAE @200ms movetime, first 2000 dev positions, reset-per-position (tc200-se2000). Legacy 50ms and no-reset auxiliary rows are excluded (protocol separation).",
                f"Intervals: {SEARCH_SE_SRC}; drawn only where raw n is recorded. Markers only: no interpolation between distinct variants.",
                "Markers are per-experiment measurements, NOT merge verdicts — merge/park/reject decisions live in metrics.csv review_verdict rows + CORRECTIONS.md.",
                f"Source: {os.path.basename(CURRENT_SERIES)} (INCLUDE rows only) · generated {generation_timestamp()} · stdlib-only tools/plot_paper_series.py",
            ]
        legend_h = 22 + 20 * len(series)
        W = 1180
        H = 60 + panel_h + 16 + legend_h + 14 + 15 * len(foot) + 24
        elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Helvetica, Arial, sans-serif">']
        elems.append(f'<text x="{W/2}" y="26" text-anchor="middle" font-size="17" font-weight="bold">{esc(title)}</text>')
        elems.append(f'<text x="{W/2}" y="44" text-anchor="middle" font-size="11.5" fill="#555">{esc(subtitle)}</text>')
        render_panel(elems, 30, 60, W - 60, panel_h, cats, series, ymin, ymax, ylabel, "",
                     ref_line=ref_val, ref_label=ref_label)
        legend_y = 60 + panel_h + 16
        legend_svg(elems, 30, legend_y, series, width=W - 60)
        footnote_svg(elems, 30, legend_y + legend_h + 14, foot)
    elems.append("</svg>")
    svg = "\n".join(elems)
    # self-check: well-formed XML
    ET.fromstring(svg)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    print(f"wrote {out_path}: {len(fam_rows)} points, {len(series)} series, "
          f"{n_intervals} intervals (raw-n rule), XML self-check OK")
    return out_path


CURRENT_SERIES = "experiments/paper/series.csv"


def main():
    global CURRENT_SERIES
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", default="experiments/paper/series.csv")
    ap.add_argument("--out-dir", default="experiments/paper")
    args = ap.parse_args()
    CURRENT_SERIES = args.series
    os.makedirs(args.out_dir, exist_ok=True)

    rows = load_series(args.series)
    print(f"loaded {len(rows)} INCLUDE rows from {args.series}")

    build_plot(rows, "static", os.path.join(args.out_dir, "plot_static_fulldev_mae.svg"),
               "Static full-dev MAE by experiment (lower is better)",
               "fixed canonical dev sample n=46,553 · pookie-clean vs local-precise are separate series · sealed heldout excluded",
               "static full-dev MAE (cp)", ref_exp="main-reference",
               ref_label="main reference 138.613237 (4546630)")
    build_plot(rows, "search", os.path.join(args.out_dir, "plot_search_mae_200ms.svg"),
               "Search-eval MAE @200ms by experiment (lower is better)",
               "first 2000 dev positions, reset-per-position · legacy 50ms and no-reset aux excluded",
               "search MAE @200ms (cp)", ref_exp="main-pre-E3",
               ref_label="canonical main 101.2 (139e4c9)")
    build_plot(rows, "winrate", os.path.join(args.out_dir, "plot_winrate_vs_sf1800_sf2500.svg"),
               "Winrate vs Stockfish 19 (UCI_Elo 1800 / 2500) — @200ms movetime gates",
               "candidate and reference arms are separate series · fixed-depth fastgates excluded · first-gate n=40 and extended n=80 campaigns separate",
               "winrate (%)")


if __name__ == "__main__":
    main()
