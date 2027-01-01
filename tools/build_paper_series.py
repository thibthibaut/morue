#!/usr/bin/env python3
"""build_paper_series.py — build the plot-ready, protocol-separated paper series.

Reads experiments/metrics.csv (the corrected ledger on main) and emits
experiments/paper/series.csv with one row per ledger row PLUS generated
reference-arm rows, each carrying an explicit INCLUDE/EXCLUDE reason.

Hard rules enforced here (see PAPER_NOTES.md addendum):
  * fixed-depth fastgate rows are NEVER mixed with @200ms movetime gates;
  * candidate and reference arms are always separate rows (arm column);
  * pookie-clean and local-precise static measurements are separate series;
  * sealed heldout rows are never included (no sealed data in the paper series);
  * pending / non-numeric / derived-duplicate values are never evidence;
  * legacy 100ms/50ms/startpos protocols are excluded from @200ms plots;
  * cross-level pooled/combined aggregates are excluded from single-level plots.

Stdlib only. No engine execution, no network, no sealed data.

Usage: python3 tools/build_paper_series.py [--metrics experiments/metrics.csv]
                                           [--out experiments/paper/series.csv]
"""
import argparse
import csv
import re
import sys

FULLDEV_METRICS = {"static_mae_dev", "static_mae_dev_local"}
SEARCH_METRIC = "search_mae_200ms"
GATE_METRICS = {"gate_sf1800_200ms", "gate_sf2500_200ms"}
GATE_EXT_METRICS = {"gate_ext_sf1800_200ms", "gate_ext_sf2500_200ms"}
POOLED_METRICS = {"gate_pooled_200ms", "gate_combined_200ms",
                  "gate_ext_pooled_200ms", "gate_combined_200ms_mainref"}

# Verdict context per experiment (from review_verdict rows + merged PR records;
# carried in the reason column only — never mixed into values).
VERDICT = {
    "E0-baseline": "baseline",
    "post-H1": "baseline (H1 merged)",
    "pre-H1-slowloop-baseline": "reference ladder (pre-H1)",
    "E2-a-bishop-pair": "merged",
    "main-pre-E3": "canonical main reference",
    "main-reference": "canonical main reference (precise 6dp)",
    "E2-c-revival": "KEEP candidate on screen (merge decision with main agent)",
    "E3-perf-quiescence": "merged (exactness+speedup standard)",
    "E3-a-LMR": "NO MERGE",
    "E3-b-aspiration": "NO MERGE",
    "E3-c-corrhist": "REVERT per pre-registered rule",
    "E4-a-PVS": "PARK / NO-GATE standalone",
    "E4-b-history": "PARK (master decision, docs PR #17 merged c4988fe); gate complete neutral",
    "E4-c-SEE": ("PARK reaffirmed after completed gate (merged PR #21: SF1800 42.5% vs 55.0% "
                 "p=0.263; SF2500 23.75% vs 12.5% p=0.192; stratified combined null); V1 draft only"),
    "E4-d-futility": "MERGE WITH FIXES (fix applied)",
    "E4-e-makeunmake": "screen PASS positive; pookie timing confirmation pending",
    "E5-a-passedpawns": "REJECTED (gene A)",
    "E5-b-drawish": ("target just missed (-2.3% vs -3% equal bucket); variant screens b2/b3 "
                     "completed per merged PR #22, both FAIL target"),
    "E5-c-mopup": "NO MERGE as-is",
    "E5-a2": "screen pending in metrics.csv (results in main docs via PR #15)",
    "E5-a3": "screen pending in metrics.csv (results in main docs via PR #15)",
    "E5-b2": ("FAIL pre-registered -3% equal-bucket target (-2.22%), all guard bands pass "
              "(merged PR #22)"),
    "E5-b3": ("target FAIL as standalone (-1.15% equal bucket); ablation answered: ~half zeroing "
              "signatures / ~half OCB-RvM scaling (merged PR #22)"),
    "E6-b-texel": "REJECT_V2B (PR #7 master; canonical +2.207% bucket breach)",
    "E6-b2-pair29": "fallback only under amended panel (PR #9)",
    "E6-c-recognizers": "CLOSED_REJECTED (PRs #6/#14; fortress win-flip + target miss)",
    "E7-combo-T2T3": "HOLD (PR #8 review: sub-noise rho/sign, dead-draw inflation)",
    "E7-t2-only": "ADVANCE_TO_GATES (PR #8 review; PR #19 open)",
    "philosophy-allocation": "audit context (PR #10)",
}

DEV_N = 46553          # fixed canonical dev sample (EXPERIMENTS.md §Dataset provenance)
DEV_N_SRC = "fixed dev sample n=46,553 (EXPERIMENTS.md §Dataset provenance; metrics.csv row 3 notes)"
SEARCH_N = 2000        # tc200-se2000 = first 2000 dev positions (METRICS.md panel #3)
SEARCH_N_SRC = "protocol tc200-se2000 = first 2000 dev positions (METRICS.md panel #3)"
GATE_N_SRC_PROTOCOL = "protocol-documented n=40 (METRICS.md panel #4: 40 games book-exit paired @200ms); row notes silent"


def is_number(s):
    try:
        float(s)
        return True
    except (ValueError, TypeError):
        return False


def parse_n(notes, protocol):
    """Raw n only where recorded: row notes, raw score x/n, or protocol tag/doc."""
    m = re.search(r"\(n=(\d+)\)", notes)
    if m:
        return m.group(1), "row notes"
    m = re.search(r"(\d+) games", notes)
    if m:
        return m.group(1), "row notes"
    m = re.search(r"\d+(?:\.\d+)?/(\d+)", notes)
    if m:
        return m.group(1), "row notes (raw score x/n)"
    m = re.search(r"-n(\d+)", protocol)
    if m:
        return m.group(1), "protocol tag"
    if "80g" in protocol:
        return "80", "protocol tag (80g)"
    if protocol == "tc200-bookexit":
        return "40", GATE_N_SRC_PROTOCOL
    return "", ""


def parse_ref_from_notes(notes):
    m = re.search(r"vs main (\d+(?:\.\d+)?)", notes)
    return m.group(1) if m else None


def verdict_tag(exp):
    return VERDICT.get(exp, "")


def classify(row, lineno, structured_mainref_keys):
    """Return list of output dicts for one metrics.csv row."""
    exp, commit, date, metric, value, proto, cond, notes = row
    base = dict(experiment=exp, commit=commit, date=date, metric=metric,
                value=value, n="", protocol="", arm="n/a",
                source=f"experiments/metrics.csv row {lineno}", reason="")
    out = []

    def excl(proto_norm, reason, arm="n/a", n="", n_src=""):
        d = dict(base)
        d.update(protocol=proto_norm, arm=arm, n=n, reason="EXCLUDE: " + reason)
        if n_src:
            d["source"] += f"; n source: {n_src}"
        out.append(d)

    def incl(proto_norm, reason, arm="n/a", n="", n_src="", metric=None):
        d = dict(base)
        if metric:
            d["metric"] = metric
        d.update(protocol=proto_norm, arm=arm, n=n, reason="INCLUDE: " + reason)
        if n_src:
            d["source"] += f"; n source: {n_src}"
        vt = verdict_tag(exp)
        if vt:
            d["reason"] += f"; verdict context: {vt}"
        out.append(d)
        return d

    # 1. ledger context rows
    if metric in ("review_verdict", "allocation_audit") or proto == "-":
        excl(f"ledger-context (raw: {proto})",
             "verdict/audit context row, non-numeric — carried in notes/addendum, not plotted")
        return out
    # 2. sealed heldout never enters the paper series
    if "heldout" in metric:
        excl(f"heldout-sealed (raw: {proto})",
             "sealed heldout — excluded from the paper series (dev-only plots; no sealed data used)")
        return out
    # 3. bench metrics
    if metric.startswith("bench_"):
        excl(f"bench (raw: {proto})", "bench/performance metric — not one of the three paper plots")
        return out
    # 4. movetime-sweep / rating-curve families
    if metric.startswith("timecurve_") or metric.startswith("ratingcurve_"):
        excl(f"movetime-sweep (raw: {proto})",
             "timecurve/ratingcurve family — separate figure; not the @200ms single-level gate series")
        return out
    # 5. fixed-depth fastgates: never mixed with @200ms movetime gates
    if metric.startswith("fastgate_"):
        n, nsrc = parse_n(notes, proto)
        excl(f"fastgate-fixeddepth (raw: {proto})",
             "fixed-depth fastgate — protocol-separated: never mixed with @200ms movetime gates",
             arm="candidate", n=n, n_src=nsrc)
        return out
    # 6. cross-level aggregates are not single-level winrates
    if metric in POOLED_METRICS:
        excl(f"pooled-aggregate (raw: {proto})",
             "cross-level pooled/combined aggregate — not a single-level winrate vs SF1800/SF2500")
        return out
    # 7. legacy 100ms / startpos protocols
    if metric.startswith("gate_startpos_") or proto.startswith("tc100"):
        n, nsrc = parse_n(notes, proto)
        extra = "; conditions=contested — CPU-contended window, lower bound only" if cond == "contested" else ""
        excl(f"gate-legacy-100ms (raw: {proto})",
             f"legacy 100ms/startpos protocol — protocol-separated from the @200ms movetime standard{extra}",
             arm="candidate", n=n, n_src=nsrc)
        return out
    # 8. non-numeric / pending values are never evidence
    if not is_number(value):
        extra = ""
        if exp in ("E5-a2", "E5-a3"):
            extra = ("; screen results recorded in main docs via merged PR #15 "
                     "(e5-a2 140.1 +1.1%, e5-a3 142.0 +2.5% vs main 138.6) but not ledgered in metrics.csv")
        if exp in ("E5-b2", "E5-b3"):
            extra = ("; screen since COMPLETED per merged PR #22 — see the appended static-v1-precise "
                     "rows for this experiment (pookie precise 6dp screen); this pending row is preserved "
                     "as history only")
        excl(f"pending (raw: {proto})",
             f"value '{value}' is pending/non-numeric — not evidence (no unverified or pending values){extra}")
        return out
    # 9/10. @200ms movetime gates (first n=40 campaign and extended n=80 campaign)
    if metric in GATE_METRICS or metric in GATE_EXT_METRICS:
        if cond != "clean":
            excl(f"gate-200ms (raw: {proto})", f"conditions={cond} — not clean evidence", arm="candidate")
            return out
        ext = metric in GATE_EXT_METRICS
        level = "1800" if "1800" in metric else "2500"
        campaign = "extended-80g" if ext else "first-40g"
        proto_norm = f"gate-200ms-{campaign} (raw: {proto})"
        n, nsrc = parse_n(notes, proto)
        incl(proto_norm,
             f"@200ms movetime gate vs SF{level}, candidate arm, clean self-contained A/B session "
             f"({'extended 80-game campaign — separate series from n=40 first gates' if ext else 'first-gate n=40 campaign'})",
             arm="candidate", n=n, n_src=nsrc)
        # reference arm: structured _mainref row preferred; else parse notes
        key = (exp, metric)
        if key not in structured_mainref_keys:
            ref = parse_ref_from_notes(notes)
            if ref is not None:
                d = dict(base)
                d.update(value=ref, protocol=proto_norm, arm="reference", n=n,
                         source=f"experiments/metrics.csv row {lineno} notes (parsed 'vs main {ref}'); same-session reference block",
                         reason=(f"INCLUDE: same-session main reference arm vs SF{level} parsed from row notes — "
                                 f"arm-separated from candidate (never mixed); n source: {nsrc or 'same paired games as candidate'}"))
                vt = verdict_tag(exp)
                if vt:
                    d["reason"] += f"; verdict context: {vt}"
                if nsrc:
                    d["source"] += f"; n source: {nsrc}"
                out.append(d)
        return out
    # 11. structured reference-arm rows
    if metric.endswith("_mainref") and metric[:-8] in GATE_METRICS:
        base_metric = metric[:-8]
        level = "1800" if "1800" in base_metric else "2500"
        n, nsrc = parse_n(notes, proto)
        reason = (f"structured same-session main reference arm vs SF{level} — arm-separated from candidate "
                  f"(self-contained A/B per METRICS.md panel #4)")
        if "candidate arm still running" in notes or "no candidate rows yet" in notes:
            reason += ("; candidate arm PENDING (no candidate rows in metrics.csv) — this reference point is "
                       "verified reference-arm data only, not evidence of candidate strength")
        incl(f"gate-200ms-first-40g (raw: {proto})", reason,
             arm="reference", n=n, n_src=nsrc, metric=base_metric)
        return out
    # 12. search MAE @200ms (the medium-loop standard)
    if metric == SEARCH_METRIC and proto == "tc200-se2000" and cond == "clean":
        incl(f"search-200ms-se2000 (raw: {proto})",
             "search-eval MAE @200ms movetime, first 2000 dev positions, reset-per-position — medium-loop metric",
             n=str(SEARCH_N), n_src=SEARCH_N_SRC)
        return out
    # 13. no-reset auxiliary
    if "noreset" in metric or "noreset" in proto:
        excl(f"search-noreset-aux (raw: {proto})",
             "stateful no-reset auxiliary — protocol-separated from the reset-per-position @200ms standard")
        return out
    # 14. legacy 50ms search protocol
    if metric.startswith("search_mae_50ms") or proto.startswith("tc50"):
        excl(f"search-legacy-50ms (raw: {proto})",
             "legacy 50ms movetime — protocol-separated from the @200ms standard")
        return out
    # 15. other search metrics (spearman/sign/depth)
    if metric.startswith("search_"):
        excl(f"search-aux (raw: {proto})", "search ranking/depth metric — not MAE (not one of the three plots)")
        return out
    # 16. static full-dev MAE (primary eval metric)
    if metric in FULLDEV_METRICS:
        if cond == "derived":
            excl(f"static-fulldev-derived (raw: {proto})",
                 "derived duplicate of another row — not an independent measurement")
            return out
        if cond == "clean":
            if proto == "static-v1-precise":
                # pookie-RUN but precise 6dp (master CPU-token screens, merged
                # PR #22): a third protocol, separate from pookie-clean 1dp
                # (static-v1) and from local-precise (clean-local) — never mixed.
                incl(f"static-fulldev-pookie-precise (raw: {proto})",
                     "static full-dev MAE on the fixed canonical dev sample (n=46,553), pookie-run "
                     "precise 6dp screen under master CPU token — separate series from pookie-clean "
                     "1dp (static-v1) and local-precise (clean-local); protocol-separated, never "
                     "averaged with either",
                     n=str(DEV_N), n_src=DEV_N_SRC)
                return out
            incl(f"static-fulldev-pookie (raw: {proto})",
                 "static full-dev MAE on the fixed canonical dev sample (n=46,553), pookie clean window — "
                 "primary eval-quality metric (contention-immune, identical positions for every variant)",
                 n=str(DEV_N), n_src=DEV_N_SRC)
            return out
        if cond == "clean-local":
            incl(f"static-fulldev-local (raw: {proto})",
                 "static full-dev MAE, local precise 6dp rescore on the same fixed sample — separate series "
                 "from pookie-clean (protocol-separated, never averaged together)",
                 n=str(DEV_N), n_src=DEV_N_SRC)
            return out
        excl(f"static-fulldev (raw: {proto})", f"conditions={cond} — not clean evidence")
        return out
    # 17. static buckets
    if metric.startswith("static_mae_dev"):
        excl(f"static-bucket (raw: {proto})", "label/piece-count bucket subset — not full-dev MAE (separate analysis)")
        return out
    # 18. static ranking metrics
    if metric.startswith("static_spearman") or metric.startswith("static_sign"):
        excl(f"static-ranking (raw: {proto})", "static ranking metric (spearman/sign) — not MAE")
        return out
    # 19. fallback (builder asserts this never happens)
    excl(f"unclassified (raw: {proto})", "UNCLASSIFIED — not one of the three paper plots (builder warning)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default="experiments/metrics.csv")
    ap.add_argument("--out", default="experiments/paper/series.csv")
    args = ap.parse_args()

    with open(args.metrics, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    header, data = rows[0], rows[1:]
    assert header == ["experiment", "commit", "date", "metric", "value",
                      "protocol", "conditions", "notes"], header

    # first pass: collect structured _mainref keys so notes-parsed reference
    # rows are only generated where no structured row exists (no duplicates)
    structured = set()
    for r in data:
        if r[3].endswith("_mainref") and r[3][:-8] in GATE_METRICS:
            structured.add((r[0], r[3][:-8]))

    out_rows = []
    warnings = 0
    for i, r in enumerate(data, start=2):
        produced = classify(r, i, structured)
        for d in produced:
            if d["reason"].startswith("EXCLUDE: UNCLASSIFIED"):
                warnings += 1
                print(f"WARNING: unclassified row {i}: {r}", file=sys.stderr)
        out_rows.extend(produced)

    # reference-only caveat post-pass: every INCLUDE reference-arm gate point
    # must have a matching candidate-arm point for the same
    # experiment/metric/campaign; if any reference-only point remains it gets a
    # VISIBLE caveat in the reason column (never silently plotted as evidence).
    gate_all = GATE_METRICS | GATE_EXT_METRICS
    cand_keys = {(d["experiment"], d["metric"], d["protocol"].split(" (")[0])
                 for d in out_rows
                 if d["reason"].startswith("INCLUDE") and d["arm"] == "candidate"}
    ref_only = 0
    for d in out_rows:
        if (d["reason"].startswith("INCLUDE") and d["arm"] == "reference"
                and d["metric"] in gate_all):
            key = (d["experiment"], d["metric"], d["protocol"].split(" (")[0])
            if key not in cand_keys:
                ref_only += 1
                d["reason"] += ("; REFERENCE-ONLY POINT — no candidate-arm row for this "
                                "experiment/metric/campaign in the ledger: visible caveat; "
                                "reference-arm data only, not evidence of candidate strength")
                print(f"CAVEAT: reference-only point {key}", file=sys.stderr)
    print(f"reference-only caveat post-pass: {ref_only} reference-only INCLUDE point(s) flagged")

    fields = ["experiment", "commit", "date", "metric", "value", "n",
              "protocol", "arm", "source", "reason"]
    import os
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for d in out_rows:
            w.writerow({k: d.get(k, "") for k in fields})

    inc = sum(1 for d in out_rows if d["reason"].startswith("INCLUDE"))
    exc = len(out_rows) - inc
    print(f"wrote {args.out}: {len(out_rows)} rows ({inc} INCLUDE, {exc} EXCLUDE) "
          f"from {len(data)} ledger rows; unclassified warnings: {warnings}")
    # protocol/arm separation self-check on INCLUDE rows
    for d in out_rows:
        if not d["reason"].startswith("INCLUDE"):
            continue
        if d["metric"].startswith("fastgate_"):
            print("ERROR: fastgate row included", file=sys.stderr); sys.exit(1)
        if d["arm"] == "reference" and "reference" not in d["reason"]:
            print("ERROR: reference arm without reference reason", file=sys.stderr); sys.exit(1)
    print("separation self-check passed (no fastgate in INCLUDE; arms labeled)")


if __name__ == "__main__":
    main()
