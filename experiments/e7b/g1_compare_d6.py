#!/usr/bin/env python3
"""Deterministic, aggregate-only comparator for the PR #24 G1 d6 logs.

Implements pr24-driver-review's binding spec sections 0-7. Stdlib-only;
engine files are read and SHA-256 hashed, never executed. No network and no
writes except --out. All CLI arguments are required; --nps-mode has no default.

Input logs must contain exactly 398 LF-terminated lines: the byte-exact driver
header, 396 data rows in suite order, and one final success sentinel. Protocol
violations exit 3 (INPUT_INVALID) without creating/modifying --out. Valid logs
are fully evaluated and produce aggregate metrics on both PASS and GATE_FAIL.

Class names are candidate-first: mate_cp means candidate mate/reference cp;
cp_mate means candidate cp/reference mate. Mate scores never enter cp means.
If cp_cp is empty, mean metrics and cp-cp-only nps are NaN and the mean-signed
bar fails closed as mean_signed_undefined; primary all-row nps remains defined.

Output is UTF-8/LF with fixed key order: provenance (including self and input
SHAs plus exact script argv), metrics, aggregate violations/flags, verdict.
No timestamps, host/environment data, FENs, per-row values, or worst lists.
"""

import argparse
import hashlib
import json
import math
import os
import re
import sys

HEADER = b"fen\tdepth\tscore_kind\tscore\tnodes\tbestmove\twall_s"
SENTINEL_RE = re.compile(
    r"^# G1-D6-COMPLETE rows=(\d+) suite_sha256=([0-9a-f]{64}) "
    r"engine_sha256=([0-9a-f]{64}) depth=(\d+)$"
)
MOVE_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")
UNSIGNED_INT_RE = re.compile(r"^[0-9]+$")
SIGNED_INT_RE = re.compile(r"^-?[0-9]+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_ROWS = 396
EXPECTED_LINES = 398


class InputInvalid(Exception):
    """The files are not a valid instance of the fixed-depth experiment."""


class UsageError(Exception):
    """Invalid CLI semantics or an unwritable/output-colliding destination."""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path, label):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise InputInvalid(f"{label}: read failed ({exc.strerror})") from None


def f6(value):
    """The spec's float formatting, including deterministic nan/inf cases."""
    return format(value, ".6f")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="g1_compare_d6.py", allow_abbrev=False,
        description="Aggregate-only PR #24 G1 d6 comparator (binding spec 0-7).",
    )
    parser.add_argument("--candidate-log", required=True)
    parser.add_argument("--reference-log", required=True)
    parser.add_argument("--suite", required=True)
    parser.add_argument("--expect-suite-sha256", required=True)
    parser.add_argument("--candidate-engine", required=True)
    parser.add_argument("--reference-engine", required=True)
    parser.add_argument("--depth", required=True, type=int)
    parser.add_argument("--flip-threshold-cp", required=True, type=int)
    parser.add_argument("--delta-count-threshold-cp", required=True, type=int)
    parser.add_argument("--mean-signed-bar-cp", required=True, type=int)
    parser.add_argument("--nps-bar-pct", required=True, type=float)
    parser.add_argument("--nps-mode", required=True, choices=("strict", "flag"))
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    if not SHA256_RE.fullmatch(args.expect_suite_sha256):
        raise UsageError("--expect-suite-sha256 must be 64 lowercase hex characters")
    if args.depth < 1:
        raise UsageError("--depth must be >= 1")
    if args.flip_threshold_cp < 0:
        raise UsageError("--flip-threshold-cp must be >= 0")
    if args.delta_count_threshold_cp < 0:
        raise UsageError("--delta-count-threshold-cp must be >= 0")
    if args.mean_signed_bar_cp < 0:
        raise UsageError("--mean-signed-bar-cp must be >= 0")
    if not math.isfinite(args.nps_bar_pct) or args.nps_bar_pct < 0:
        raise UsageError("--nps-bar-pct must be finite and >= 0")
    for name in ("candidate_log", "reference_log", "suite", "candidate_engine",
                 "reference_engine", "out"):
        if not getattr(args, name):
            raise UsageError(f"--{name.replace('_', '-')} must be nonempty")

    destination = os.path.abspath(args.out)
    inputs = (args.candidate_log, args.reference_log, args.suite,
              args.candidate_engine, args.reference_engine, __file__)
    if any(destination == os.path.abspath(path) for path in inputs):
        raise UsageError("--out must not overwrite an input or the comparator")
    return args


def parse_suite(data, expected_sha):
    actual_sha = sha256_bytes(data)
    if actual_sha != expected_sha:
        raise InputInvalid("suite SHA-256 does not match --expect-suite-sha256")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputInvalid("suite: invalid UTF-8") from None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != EXPECTED_ROWS:
        raise InputInvalid(f"suite: expected {EXPECTED_ROWS} nonempty lines, got {len(lines)}")
    return lines, actual_sha


def parse_row(fields, requested_depth, arm, row_number):
    def invalid(field):
        raise InputInvalid(f"{arm} row {row_number}: invalid {field}")

    if len(fields) != 7:
        invalid("field count")
    _fen, depth_text, kind, score_text, nodes_text, bestmove, wall_text = fields
    if not UNSIGNED_INT_RE.fullmatch(depth_text):
        invalid("depth")
    try:
        depth = int(depth_text)
    except ValueError:
        invalid("depth")
    if depth < 1 or depth > requested_depth:
        invalid("depth")
    if kind not in ("cp", "mate"):
        invalid("score_kind")
    if kind == "cp" and depth != requested_depth:
        invalid("cp depth")
    if not SIGNED_INT_RE.fullmatch(score_text):
        invalid("score")
    try:
        score = int(score_text)
    except ValueError:
        invalid("score")
    if kind == "mate" and score == 0:
        invalid("mate score zero")
    if not UNSIGNED_INT_RE.fullmatch(nodes_text):
        invalid("nodes")
    try:
        nodes = int(nodes_text)
    except ValueError:
        invalid("nodes")
    if nodes < 1:
        invalid("nodes")
    if not MOVE_RE.fullmatch(bestmove):
        invalid("bestmove")
    try:
        wall = float(wall_text)
    except ValueError:
        invalid("wall_s")
    if not math.isfinite(wall) or wall <= 0:
        invalid("wall_s")
    return {
        "depth": depth, "kind": kind, "score": score, "nodes": nodes,
        "bestmove": bestmove, "wall": wall,
    }


def parse_log(data, suite_lines, suite_sha, engine_sha, requested_depth, arm):
    if b"\r" in data:
        raise InputInvalid(f"{arm}: non-LF line ending")
    if not data.endswith(b"\n") or data.endswith(b"\n\n"):
        raise InputInvalid(f"{arm}: file must end with exactly one LF")
    raw_lines = data[:-1].split(b"\n")
    if len(raw_lines) != EXPECTED_LINES or any(not line for line in raw_lines):
        raise InputInvalid(f"{arm}: expected {EXPECTED_LINES} nonblank LF-terminated lines")
    if raw_lines[0] != HEADER:
        raise InputInvalid(f"{arm}: header mismatch")
    try:
        lines = [line.decode("utf-8") for line in raw_lines]
    except UnicodeDecodeError:
        raise InputInvalid(f"{arm}: invalid UTF-8") from None

    match = SENTINEL_RE.fullmatch(lines[-1])
    if not match:
        raise InputInvalid(f"{arm}: missing/malformed final sentinel")
    rows_text, sentinel_suite_sha, sentinel_engine_sha, depth_text = match.groups()
    try:
        sentinel_rows = int(rows_text)
        sentinel_depth = int(depth_text)
    except ValueError:
        raise InputInvalid(f"{arm}: non-integer sentinel count/depth") from None
    if sentinel_rows != EXPECTED_ROWS or len(lines) - 2 != EXPECTED_ROWS:
        raise InputInvalid(f"{arm}: sentinel/data row count mismatch")
    if len(suite_lines) != EXPECTED_ROWS:
        raise InputInvalid(f"{arm}: suite row count mismatch")
    if sentinel_suite_sha != suite_sha:
        raise InputInvalid(f"{arm}: sentinel suite SHA mismatch")
    if sentinel_engine_sha != engine_sha:
        raise InputInvalid(f"{arm}: sentinel engine SHA mismatch")
    if sentinel_depth != requested_depth:
        raise InputInvalid(f"{arm}: sentinel depth mismatch")

    rows = []
    for index in range(EXPECTED_ROWS):
        fields = lines[index + 1].split("\t")
        if len(fields) != 7:
            raise InputInvalid(f"{arm} row {index + 1}: invalid field count")
        if fields[0] != suite_lines[index]:
            raise InputInvalid(f"{arm} row {index + 1}: FEN/order mismatch")
        rows.append(parse_row(fields, requested_depth, arm, index + 1))
    return rows


def ratio(nodes, wall):
    try:
        value = nodes / wall
    except (OverflowError, ZeroDivisionError):
        raise InputInvalid("invalid nps division") from None
    if not math.isfinite(value) or value <= 0:
        raise InputInvalid("non-finite/non-positive nps aggregate")
    return value


def compute_metrics(candidate, reference, args):
    counts = {
        "n_cp_cp": 0, "n_mate_mate": 0, "n_mate_cp": 0, "n_cp_mate": 0,
        "n_mate_mate_ok": 0, "n_mate_mate_score_mismatch": 0,
        "n_mate_mate_bestmove_mismatch": 0, "n_mate_depth_diff": 0,
        "n_delta_gt_50": 0, "n_flip_eligible": 0, "n_flip": 0,
        "n_bestmove_diff_below_threshold": 0,
    }
    delta_sum = 0.0
    abs_delta_sum = 0.0
    nodes = {"candidate": 0, "reference": 0, "candidate_cp": 0, "reference_cp": 0}
    walls = {"candidate": 0.0, "reference": 0.0, "candidate_cp": 0.0, "reference_cp": 0.0}
    row_nps = {"candidate": [], "reference": []}

    for cand, ref in zip(candidate, reference):
        for arm, row in (("candidate", cand), ("reference", ref)):
            nodes[arm] += row["nodes"]
            walls[arm] += row["wall"]
            row_nps[arm].append(ratio(row["nodes"], row["wall"]))

        if cand["kind"] == "cp" and ref["kind"] == "cp":
            counts["n_cp_cp"] += 1
            try:
                delta = float(cand["score"] - ref["score"])
            except OverflowError:
                raise InputInvalid("cp score delta exceeds float64") from None
            delta_sum += delta
            abs_delta_sum += abs(delta)
            if abs(delta) > args.delta_count_threshold_cp:
                counts["n_delta_gt_50"] += 1
            nodes["candidate_cp"] += cand["nodes"]
            nodes["reference_cp"] += ref["nodes"]
            walls["candidate_cp"] += cand["wall"]
            walls["reference_cp"] += ref["wall"]
            if abs(ref["score"]) >= args.flip_threshold_cp:
                counts["n_flip_eligible"] += 1
                if cand["bestmove"] != ref["bestmove"]:
                    counts["n_flip"] += 1
            elif cand["bestmove"] != ref["bestmove"]:
                counts["n_bestmove_diff_below_threshold"] += 1
        elif cand["kind"] == "mate" and ref["kind"] == "mate":
            counts["n_mate_mate"] += 1
            score_same = cand["score"] == ref["score"]
            move_same = cand["bestmove"] == ref["bestmove"]
            if score_same and move_same:
                counts["n_mate_mate_ok"] += 1
                if cand["depth"] != ref["depth"]:
                    counts["n_mate_depth_diff"] += 1
            else:
                if not score_same:
                    counts["n_mate_mate_score_mismatch"] += 1
                if not move_same:
                    counts["n_mate_mate_bestmove_mismatch"] += 1
        elif cand["kind"] == "mate":
            counts["n_mate_cp"] += 1
        else:
            counts["n_cp_mate"] += 1

    partition = sum(counts[key] for key in ("n_cp_cp", "n_mate_mate", "n_mate_cp", "n_cp_mate"))
    if partition != EXPECTED_ROWS:
        raise InputInvalid(f"row class partition is {partition}, expected {EXPECTED_ROWS}")

    n_cp = counts["n_cp_cp"]
    mean_signed = delta_sum / n_cp if n_cp else float("nan")
    mean_abs = abs_delta_sum / n_cp if n_cp else float("nan")
    if not math.isfinite(delta_sum) or not math.isfinite(abs_delta_sum):
        raise InputInvalid("non-finite cp delta aggregate")

    nps_candidate = ratio(nodes["candidate"], walls["candidate"])
    nps_reference = ratio(nodes["reference"], walls["reference"])
    nps_regression = (nps_reference - nps_candidate) / nps_reference
    if not math.isfinite(nps_regression):
        raise InputInvalid("non-finite nps regression")

    if n_cp:
        nps_candidate_cp = ratio(nodes["candidate_cp"], walls["candidate_cp"])
        nps_reference_cp = ratio(nodes["reference_cp"], walls["reference_cp"])
        nps_cp_regression = (nps_reference_cp - nps_candidate_cp) / nps_reference_cp
        if not math.isfinite(nps_cp_regression):
            raise InputInvalid("non-finite cp-cp nps regression")
    else:
        nps_candidate_cp = nps_reference_cp = nps_cp_regression = float("nan")

    def row_stats(arm):
        values = row_nps[arm]
        total = 0.0
        for value in values:
            total += value
        mean = total / len(values)
        if not math.isfinite(mean):
            raise InputInvalid("non-finite per-row nps mean")
        return min(values), mean, max(values)

    cand_min, cand_mean, cand_max = row_stats("candidate")
    ref_min, ref_mean, ref_max = row_stats("reference")
    metrics = dict(counts)
    metrics.update({
        "mean_signed": mean_signed, "mean_abs": mean_abs,
        "nps_candidate": nps_candidate, "nps_reference": nps_reference,
        "nps_regression": nps_regression,
        "nps_candidate_row_min": cand_min, "nps_candidate_row_mean": cand_mean,
        "nps_candidate_row_max": cand_max,
        "nps_reference_row_min": ref_min, "nps_reference_row_mean": ref_mean,
        "nps_reference_row_max": ref_max,
        "nps_candidate_cp_cp": nps_candidate_cp,
        "nps_reference_cp_cp": nps_reference_cp,
        "nps_cp_cp_regression": nps_cp_regression,
    })

    violations = []
    if counts["n_flip"]:
        violations.append("n_flip")
    if counts["n_mate_mate_score_mismatch"]:
        violations.append("n_mate_mate_score_mismatch")
    if counts["n_mate_mate_bestmove_mismatch"]:
        violations.append("n_mate_mate_bestmove_mismatch")
    if counts["n_mate_cp"]:
        violations.append("n_mate_cp")
    if counts["n_cp_mate"]:
        violations.append("n_cp_mate")
    if not n_cp:
        violations.append("mean_signed_undefined")
    elif abs(mean_signed) > args.mean_signed_bar_cp:
        violations.append("mean_signed_abs_gt_bar")

    nps_bar = args.nps_bar_pct / 100.0
    flags = []
    if nps_regression > nps_bar:
        if args.nps_mode == "strict":
            violations.append("nps_regression_gt_bar")
        else:
            flags.append("nps_regression_gt_bar_flag")
    verdict = "GATE_FAIL" if violations else "GATE_PASS"
    return metrics, violations, flags, verdict


METRIC_KEYS = (
    "n_cp_cp", "n_mate_mate", "n_mate_cp", "n_cp_mate",
    "n_mate_mate_ok", "n_mate_mate_score_mismatch",
    "n_mate_mate_bestmove_mismatch", "n_mate_depth_diff",
    "mean_signed", "mean_abs", "n_delta_gt_50",
    "n_flip_eligible", "n_flip", "n_bestmove_diff_below_threshold",
    "nps_candidate", "nps_reference", "nps_regression",
    "nps_candidate_row_min", "nps_candidate_row_mean", "nps_candidate_row_max",
    "nps_reference_row_min", "nps_reference_row_mean", "nps_reference_row_max",
    "nps_candidate_cp_cp", "nps_reference_cp_cp", "nps_cp_cp_regression",
)
FLOAT_KEYS = {
    "mean_signed", "mean_abs", "nps_candidate", "nps_reference", "nps_regression",
    "nps_candidate_row_min", "nps_candidate_row_mean", "nps_candidate_row_max",
    "nps_reference_row_min", "nps_reference_row_mean", "nps_reference_row_max",
    "nps_candidate_cp_cp", "nps_reference_cp_cp", "nps_cp_cp_regression",
}


def render_output(args, argv_list, hashes, metrics, violations, flags, verdict):
    lines = [
        "comparator=g1_compare_d6.py",
        f"comparator_sha256={hashes['self']}",
        f"argv_json={json.dumps(argv_list, ensure_ascii=True)}",
        f"candidate_log_sha256={hashes['candidate_log']}",
        f"reference_log_sha256={hashes['reference_log']}",
        f"suite_sha256={hashes['suite']}",
        f"candidate_engine_sha256={hashes['candidate_engine']}",
        f"reference_engine_sha256={hashes['reference_engine']}",
        f"depth={args.depth}",
        f"flip_threshold_cp={args.flip_threshold_cp}",
        f"delta_count_threshold_cp={args.delta_count_threshold_cp}",
        f"mean_signed_bar_cp={args.mean_signed_bar_cp}",
        f"nps_bar_pct={f6(args.nps_bar_pct)}",
        f"nps_mode={args.nps_mode}",
    ]
    for key in METRIC_KEYS:
        value = metrics[key]
        lines.append(f"{key}={f6(value) if key in FLOAT_KEYS else value}")
    lines.append("violations=" + (",".join(violations) if violations else "none"))
    lines.append("flags=" + (",".join(flags) if flags else "none"))
    lines.append(f"verdict={verdict}")
    return "\n".join(lines) + "\n"


def run(args, argv_list):
    suite_bytes = read_bytes(args.suite, "suite")
    suite_lines, suite_sha = parse_suite(suite_bytes, args.expect_suite_sha256)
    candidate_engine_sha = sha256_bytes(read_bytes(args.candidate_engine, "candidate engine"))
    reference_engine_sha = sha256_bytes(read_bytes(args.reference_engine, "reference engine"))
    if candidate_engine_sha == reference_engine_sha:
        raise InputInvalid("candidate and reference engine SHA-256 are identical")

    candidate_bytes = read_bytes(args.candidate_log, "candidate log")
    reference_bytes = read_bytes(args.reference_log, "reference log")
    candidate = parse_log(candidate_bytes, suite_lines, suite_sha,
                          candidate_engine_sha, args.depth, "candidate")
    reference = parse_log(reference_bytes, suite_lines, suite_sha,
                          reference_engine_sha, args.depth, "reference")
    metrics, violations, flags, verdict = compute_metrics(candidate, reference, args)
    hashes = {
        "self": sha256_bytes(read_bytes(__file__, "comparator")),
        "candidate_log": sha256_bytes(candidate_bytes),
        "reference_log": sha256_bytes(reference_bytes),
        "suite": suite_sha,
        "candidate_engine": candidate_engine_sha,
        "reference_engine": reference_engine_sha,
    }
    output = render_output(args, argv_list, hashes, metrics, violations, flags, verdict)
    return output, 1 if verdict == "GATE_FAIL" else 0


def main(argv=None):
    try:
        args = parse_args(argv)
        argv_list = list(sys.argv) if argv is None else [__file__, *argv]
        output, exit_code = run(args, argv_list)
        try:
            with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(output)
        except OSError as exc:
            raise UsageError(f"cannot write --out ({exc.strerror})") from None
        return exit_code
    except UsageError as exc:
        print(f"g1_compare_d6: usage error: {exc}", file=sys.stderr)
        return 2
    except InputInvalid as exc:
        print(f"g1_compare_d6: INPUT_INVALID: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
