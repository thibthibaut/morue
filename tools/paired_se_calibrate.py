#!/usr/bin/env python3
"""Paired-SE calibration and provenance record on the public dev panel (morue HL paper).

Computes per-position paired differences between the exact reference engine
("main") and one or more exact candidate engines on the public dev TSV and
emits ONE versioned aggregate JSON provenance record on stdout.  Stdlib only.

Development status: synthetic fixtures only.  No real engine has been run and
no sealed/holdout data has been accessed while developing this tool; the real
public-dev run happens only after master review grants the CPU token.

TSV input (repo canonical format, FRESH_HOLDOUT_PROTOCOL.md): headerless UTF-8,
exactly two tab-separated columns per row: <four-field-FEN>\\t<cp-label>.

Engine contract (repo `--eval` batch mode, tools/static_mae.py):
    argv:  <engine> --eval
    stdin: one FEN per line (a batch of positions, in TSV row order)
    stdout: exactly one numeric cp score per line, same order
Any nonzero returncode, line-count mismatch, non-numeric line (including the
"ERROR" lines static_mae.py tolerates), or timeout aborts the whole run:
paired calibration requires complete pairing, so nothing is dropped.

Output: a single aggregate JSON document (schema_version 3) containing
provenance (dev TSV SHA-256/count, main + candidate source commits and binary
SHA-256s, scorer SHA-256, candidate-set hash), exact dev bucket/sign counts,
per-candidate per-bucket paired statistics for the MAE metric and the sign
metric, max paired sample SD across candidates for full + all seven canonical
buckets, and the FINAL consolidated SE decision rule (master correction):
flat empirical margin 1.25 (heavy-tail bootstrap reached 1.2005; NOT a claimed
universal 95% UCB), exact SD0 = 0.5*sqrt(dev_total_n) computed at full double
precision and never rounded down or hard-coded, per-bucket
asserted = max(exact_asserted, legacy_reference) floor,
SD_star = max(SD0, margin*max paired SD), the sign analog with SD0_SIGN = 0.5,
rho guard-only 1/sqrt(target_n), A7.4 scaling, and the worksheet rule.
No per-position scores, FENs, labels, or d_i values are emitted.  All floats
are emitted at full double precision.  Before emitting, the tool recomputes
every derived decision value from the raw JSON fields (dev_n, max_paired_sd,
full-precision constants) and cross-checks the stored values — assertions on
stored values alone would be tautological; any mismatch aborts the run.
The tool reports statistics only; it does not choose candidates or weights
(see PRE-REGISTRATION.md).

Usage:
    python3 tools/paired_se_calibrate.py \\
        --tsv sample_dev.tsv \\
        --reference-engine /path/to/main-binary --reference-commit <sha> \\
        --candidate candA=/path/to/binA --candidate-commit candA=<sha> \\
        [--jobs 1|2] [--batch-size N] [--target-n 11694] [--margin 1.25] ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial

TOOL_NAME = "paired_se_calibrate"
TOOL_VERSION = "3.0.0"
SCHEMA_VERSION = 3
RECORD_TYPE = "paired-se-calibration-provenance"

DEFAULT_TARGET_N = 11_694
MAX_JOBS = 2
DEFAULT_JOBS = 1
DEFAULT_BATCH_SIZE = 512
DEFAULT_ENGINE_TIMEOUT_SECONDS = 600.0

# FINAL consolidated SE rule (master correction; supersedes the earlier 1.05
# margin).  Flat EMPIRICAL SD inflation margin: the heavy-tail bootstrap
# reached 1.2005, so 1.25 is used as an empirical margin, NOT as a claimed
# universal 95% UCB.  The measured-SD threshold SD0/margin is computed at run
# time from the exact SD0 — never hard-coded.
DEFAULT_MARGIN = 1.25
# SD0 = 0.5*sqrt(dev_total_n), computed exactly at run time from the actual
# TSV row count and never rounded down.  Production dev n=46553 gives
# 107.88072116926175.  Worst-case sign SD0 is 0.5.
DEFAULT_SD0_SIGN = 0.5
SIGN_LEGACY_AGREEMENT = 0.76  # legacy sign reference: sqrt(p*(1-p)/floor(n_prop_sign))
SIGN_MIN_ABS_LABEL = 100.0

# Master-supplied legacy reference SEs (cp) per canonical bucket.  asserted_se
# is max(exact_asserted_se, legacy_reference_se): a no-relaxation floor.
# Master names: endgame = lt10pc, decisive300 = additive_ge300.
DEFAULT_LEGACY_REFERENCE_SE = {
    "full": 0.9976134511,
    "equal": 1.09,
    "100-500": 2.89,
    ">=500": 4.71,
    "ge20pc": 1.70,
    "pc10-19": 1.58,
    "lt10pc": 1.98,
    "additive_ge300": 3.27,
}

BUCKET_ORDER = [
    "full",
    "equal",
    "100-500",
    ">=500",
    "additive_ge300",
    "ge20pc",
    "pc10-19",
    "lt10pc",
]
BUCKET_DEFINITIONS = {
    "full": "all TSV rows",
    "equal": "|label| < 100",
    "100-500": "100 <= |label| < 500",
    ">=500": "|label| >= 500",
    "additive_ge300": "|label| >= 300 (additive: overlaps the equal/100-500/>=500 partition)",
    "ge20pc": "FEN piece count >= 20",
    "pc10-19": "10 <= FEN piece count <= 19",
    "lt10pc": "FEN piece count < 10",
}
PIECE_CHARS = frozenset("pnbrqkPNBRQK")
RANK_DIGITS = frozenset("12345678")
COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")

ASSUMPTIONS = [
    "TSV format: headerless UTF-8, exactly two tab-separated columns <FEN>\\t<label> per row "
    "(repo canonical format; blank lines skipped); labels are cp (integers per protocol, floats "
    "accepted); any malformed row aborts with its row index; FENs are passed to engines exactly "
    "as stored in the TSV.",
    "Pairing is by TSV row order. MAE metric: d_i = |C_i - L_i| - |R_i - L_i| (cp; positive d_i = "
    "candidate has the larger absolute error). SIGN metric on rows with |label| >= 100: A_i = 1 if "
    "(R_i > 0) == (L_i > 0) else 0 (main correct), B_i likewise for the candidate, d_i = A_i - B_i "
    "in {-1,0,+1}; the paired SD is the sample SD of d_i (NOT the SD of an individual indicator); "
    "sign buckets are bucket ∩ {|label| >= 100}, so the equal bucket has n = 0 for the sign metric.",
    "Buckets are canonical per tools/static_mae.py: equal |label|<100; 100-500: 100<=|label|<500; "
    ">=500; piece count (alpha characters in the FEN placement field) >=20 / 10-19 / <10 — plus the "
    "additive |label|>=300 bucket, which overlaps the label partition.",
    "Statistics: sample SD uses ddof=1; buckets with n < 2 report null SD/SE; SE_dev = SD/sqrt(n_dev); "
    "SE_target = SD/sqrt(target_total_n * n_dev_bucket / n_dev_total) (descriptive per-candidate "
    "planning values using dev bucket proportions).",
    "FINAL consolidated SE rule (supersedes the earlier 1.05 margin): flat empirical margin 1.25 "
    "(heavy-tail bootstrap reached 1.2005; NOT a claimed universal 95% UCB). SD0 = 0.5*sqrt(dev_total_n) "
    "computed at full double precision, never rounded down and never hard-coded (production dev "
    "n=46553 gives 107.88072116926175); the measured-SD threshold SD0/margin is computed, not "
    "hard-coded. Per MAE bucket: n_prop = dev_bucket_n*target_total_n/dev_total_n; exact_asserted = "
    "SD0/sqrt(n_prop); asserted = max(exact_asserted, legacy_reference); SD_star = max(SD0, "
    "margin*max paired SD across candidates); runtime final_SE = max(asserted, "
    "SD_star/sqrt(actual sealed bucket n)) with asserts final >= asserted and final >= "
    "SD0/sqrt(actual n). The full bucket has n_prop = target_total_n exactly.",
    "Sign rule: SD0_SIGN = 0.5 (worst case); n_prop_sign = dev_sign_n*target_total_n/dev_total_n "
    "UNROUNDED for the SD0_SIGN/sqrt(n_prop_sign) term; only the legacy p=0.76 reference uses "
    "floor(n_prop_sign): legacy_reference = sqrt(0.76*0.24/floor(n_prop_sign)); asserted = "
    "max(legacy_reference, SD0_SIGN/sqrt(n_prop_sign)); SD_star_sign = max(SD0_SIGN, margin*max "
    "paired correctness-difference SD); runtime final = max(asserted, SD_star_sign/sqrt(actual "
    "sign_n)) with both floor asserts.",
    "Rho: SE_RHO = 1/sqrt(target_total_n) exactly (1/sqrt(11694) in production; 1/sqrt(N) for a "
    "fresh target N), guard-only yardstick; no rigorous paired estimator for Spearman rho "
    "differences is implemented or claimed.",
    "A7.4: if the full pin rises (SD_star_full > SD0), fresh sample sizing scales "
    "x(SD_star_full/SD0)^2, MDE scales linearly x(SD_star_full/SD0), and power is RECOMPUTED (not "
    "scaled); for a fresh target N, bucket n = dev_n*N/dev_total_n and SE_RHO = 1/sqrt(N). "
    "Master reference points at ratio 1.25: power ~0.141 single / ~0.0395 Holm-1.",
    "Worksheet/decision hygiene: the decision worksheet must show asserted/calibrated/final SE and "
    "sensitivity together with calibration SHA/provenance; a pending or missing calibration JSON "
    "hard-aborts any sealed-panel decision; exact values are read from this JSON at full precision "
    "(no hardcoded rounded constants); before runtime floor assertions, exact_asserted and SD_star "
    "must be RECOMPUTED from raw JSON fields (dev_n, max_paired_sd, full-precision constants) and "
    "cross-checked against stored values — assertions on stored values alone are tautological.",
    "Engine contract: <engine> --eval, one FEN per line on stdin, exactly one numeric score per "
    "line on stdout in input order; nonzero returncode, count mismatch, non-numeric line "
    "(including 'ERROR'), or timeout aborts the run with no JSON emitted; error messages carry "
    "counts, paths, and row indices only (engine stderr is never echoed).",
    "Provenance: binary SHA-256s are computed over raw file bytes at run time; source commits are "
    "master-supplied and recorded as given (the tool does not verify commit<->binary binding); "
    "scorer SHA-256 is over this file's bytes; the candidate-set hash follows "
    "candidate_set_hash_definition.",
    "Concurrency: engines run one at a time; within an engine at most --jobs (max 2) batches run "
    "concurrently and results are reassembled by original position index, so completion order "
    "cannot affect pairing.",
    "Aggregate-only output: no per-position scores, FENs, labels, or d_i values appear in the "
    "output; all floats are emitted at full double precision (never rounded down). Scope: "
    "statistics only — the tool does not choose candidates, weights, or pins. Development used "
    "synthetic fixtures only; no real engines were run and no sealed/holdout data was accessed.",
]


class CalibrationError(RuntimeError):
    """Fatal error whose message is safe to show: counts, paths, row indices only — never row data."""


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def piece_count(fen: str, row_desc: str) -> int:
    """Piece count = alpha characters in the FEN placement field (repo convention)."""
    fields = fen.split()
    if not fields:
        raise CalibrationError(f"{row_desc}: empty FEN field")
    placement = fields[0]
    ranks = placement.split("/")
    if len(ranks) != 8:
        raise CalibrationError(f"{row_desc}: FEN placement field does not have 8 ranks")
    count = 0
    for rank in ranks:
        squares = 0
        for ch in rank:
            if ch in PIECE_CHARS:
                count += 1
                squares += 1
            elif ch in RANK_DIGITS:
                squares += int(ch)
            else:
                raise CalibrationError(f"{row_desc}: invalid character in FEN placement field")
        if squares != 8:
            raise CalibrationError(f"{row_desc}: FEN rank does not sum to 8 squares")
    return count


def load_tsv(path: str) -> tuple[list[tuple[str, float, int]], str]:
    """Return (rows, tsv_sha256); rows are (fen, label, piece_count) in file order."""
    if not os.path.isfile(path):
        raise CalibrationError(f"TSV not found: {path}")
    digest = sha256_file(path)
    rows: list[tuple[str, float, int]] = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        for i, raw in enumerate(f):
            line = raw.rstrip("\n")
            if line == "":
                continue
            row_desc = f"TSV row {i + 1}"
            parts = line.split("\t")
            if len(parts) != 2:
                raise CalibrationError(
                    f"{row_desc}: expected exactly 2 tab-separated columns, got {len(parts)}"
                )
            fen = parts[0].strip()
            label_raw = parts[1].strip()
            if not fen:
                raise CalibrationError(f"{row_desc}: empty FEN")
            try:
                label = float(label_raw)
            except ValueError:
                raise CalibrationError(f"{row_desc}: label is not numeric")
            if not math.isfinite(label):
                raise CalibrationError(f"{row_desc}: label is not finite")
            rows.append((fen, label, piece_count(fen, row_desc)))
    if not rows:
        raise CalibrationError("TSV has no data rows")
    return rows, digest


def bucket_membership(label: float, pieces: int) -> dict[str, bool]:
    a = abs(label)
    return {
        "full": True,
        "equal": a < 100,
        "100-500": 100 <= a < 500,
        ">=500": a >= 500,
        "additive_ge300": a >= 300,
        "ge20pc": pieces >= 20,
        "pc10-19": 10 <= pieces <= 19,
        "lt10pc": pieces < 10,
    }


def run_engine_batch(engine_path: str, fens: list[str], timeout: float) -> list[float]:
    """Run one batch through `<engine> --eval`; return scores in input order."""
    try:
        proc = subprocess.run(
            [engine_path, "--eval"],
            input="".join(fen + "\n" for fen in fens),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise CalibrationError(
            f"engine {engine_path} timed out on a batch of {len(fens)} positions "
            f"after {timeout} seconds"
        )
    if proc.returncode != 0:
        raise CalibrationError(
            f"engine {engine_path} exited with returncode {proc.returncode} "
            f"on a batch of {len(fens)} positions"
        )
    lines = proc.stdout.splitlines()
    if len(lines) != len(fens):
        raise CalibrationError(
            f"engine {engine_path} returned {len(lines)} score lines for {len(fens)} "
            f"input positions (count mismatch)"
        )
    scores = []
    for j, line in enumerate(lines):
        text = line.strip()
        try:
            value = float(text)
        except ValueError:
            raise CalibrationError(
                f"engine {engine_path} produced a malformed (non-numeric) score on line "
                f"{j + 1} of a batch of {len(fens)}"
            )
        if not math.isfinite(value):
            raise CalibrationError(
                f"engine {engine_path} produced a non-finite score on line {j + 1} of a batch"
            )
        scores.append(value)
    return scores


def run_engine(
    engine_path: str,
    fens: list[str],
    jobs: int,
    batch_size: int,
    timeout: float,
    batch_runner=None,
) -> list[float]:
    """Score all FENs with one engine; returns scores in original TSV order.

    Batches may complete in any order; results are reassembled by position index.
    """
    runner = batch_runner if batch_runner is not None else partial(run_engine_batch, timeout=timeout)
    n = len(fens)
    starts = list(range(0, n, batch_size))
    results: list[float | None] = [None] * n

    def run_one(start: int):
        batch = fens[start : start + batch_size]
        scores = runner(engine_path, batch)
        if len(scores) != len(batch):
            raise CalibrationError(
                f"internal error: batch runner returned {len(scores)} scores for {len(batch)} positions"
            )
        return start, scores

    if jobs <= 1 or len(starts) <= 1:
        for start in starts:
            s, scores = run_one(start)
            results[s : s + len(scores)] = scores
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(run_one, start) for start in starts]
            for fut in futures:
                s, scores = fut.result()
                results[s : s + len(scores)] = scores
    if any(v is None for v in results):
        raise CalibrationError("internal error: incomplete score assembly")
    return results  # type: ignore[return-value]


def mean_of(xs: list[float]):
    return sum(xs) / len(xs) if xs else None


def sample_sd(xs: list[float]):
    """Sample standard deviation (ddof=1); None when n < 2."""
    n = len(xs)
    if n < 2:
        return None
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def se_at_n(sd, n: int):
    if sd is None or n < 2:
        return None
    return sd / math.sqrt(n)


def se_scaled_to_target(sd, n_bucket: int, n_full: int, target_total_n: int):
    """Descriptive planning SE at the target total n using dev bucket proportions."""
    if sd is None or n_full <= 0 or n_bucket <= 0:
        return None
    target_bucket_n = target_total_n * n_bucket / n_full
    if target_bucket_n <= 0:
        return None
    return sd / math.sqrt(target_bucket_n)


def paired_mae_d(candidate_scores, reference_scores, labels) -> list[float]:
    return [abs(c - l) - abs(r - l) for c, r, l in zip(candidate_scores, reference_scores, labels)]


def sign_correct(score: float, label: float) -> int:
    """Repo sign-agreement rule (tools/static_mae.py): (score > 0) == (label > 0)."""
    return 1 if (score > 0) == (label > 0) else 0


def paired_sign_d(candidate_scores, reference_scores, labels) -> list[float]:
    """d_i = A_i - B_i, A_i = main correct, B_i = candidate correct (all rows)."""
    return [sign_correct(r, l) - sign_correct(c, l) for c, r, l in zip(candidate_scores, reference_scores, labels)]


def compute_mae_stats(d_values, memberships, n_full: int, target_total_n: int) -> dict:
    out = {}
    for bucket in BUCKET_ORDER:
        ds = [d for d, m in zip(d_values, memberships) if m[bucket]]
        n = len(ds)
        sd = sample_sd(ds)
        out[bucket] = {
            "n": n,
            "mean_d": mean_of(ds),
            "sd_d": sd,
            "se_dev": se_at_n(sd, n),
            "se_target": se_scaled_to_target(sd, n, n_full, target_total_n),
        }
    return out


def compute_sign_stats(d_values, a_values, b_values, memberships, labels) -> dict:
    """Sign metric stats; buckets are intersected with |label| >= SIGN_MIN_ABS_LABEL."""
    out = {}
    for bucket in BUCKET_ORDER:
        idx = [
            i
            for i, (m, l) in enumerate(zip(memberships, labels))
            if m[bucket] and abs(l) >= SIGN_MIN_ABS_LABEL
        ]
        n = len(idx)
        ds = [d_values[i] for i in idx]
        out[bucket] = {
            "n": n,
            "mean_d": mean_of(ds),
            "sd_d": sample_sd(ds),
            "reference_correct_rate": mean_of([a_values[i] for i in idx]),
            "candidate_correct_rate": mean_of([b_values[i] for i in idx]),
        }
    return out


def max_with_argmax(per_candidate: dict, bucket: str, key: str):
    """Max across candidates (insertion order = CLI order; first wins ties)."""
    best_value = None
    best_label = None
    for label, buckets in per_candidate.items():
        value = buckets[bucket][key]
        if value is None:
            continue
        if best_value is None or value > best_value:
            best_value, best_label = value, label
    return best_value, best_label


def mae_max_section(per_candidate: dict) -> dict:
    out = {}
    for bucket in BUCKET_ORDER:
        max_sd, c_sd = max_with_argmax(per_candidate, bucket, "sd_d")
        max_se_dev, c_dev = max_with_argmax(per_candidate, bucket, "se_dev")
        max_se_target, c_target = max_with_argmax(per_candidate, bucket, "se_target")
        out[bucket] = {
            "max_sd_d": max_sd,
            "max_sd_d_candidate": c_sd,
            "max_se_dev": max_se_dev,
            "max_se_dev_candidate": c_dev,
            "max_se_target": max_se_target,
            "max_se_target_candidate": c_target,
        }
    return out


def sign_max_section(per_candidate: dict) -> dict:
    out = {}
    for bucket in BUCKET_ORDER:
        max_sd, c_sd = max_with_argmax(per_candidate, bucket, "sd_d")
        out[bucket] = {"max_sd_d": max_sd, "max_sd_d_candidate": c_sd}
    return out


# ---------------------------------------------------------------------------
# FINAL consolidated SE rule helpers (master correction).  All constants are
# computed at full double precision from raw counts — never hard-coded and
# never rounded down.
# ---------------------------------------------------------------------------


def sd0_for(dev_total_n: int) -> float:
    """Exact pre-registered SD0 = 0.5*sqrt(dev_total_n); never rounded down."""
    return 0.5 * math.sqrt(dev_total_n)


def n_prop_for(dev_bucket_n: int, target_total_n: int, dev_total_n: int) -> float:
    """n_prop = dev_bucket_n * target_total_n / dev_total_n (exact dev counts)."""
    return dev_bucket_n * target_total_n / dev_total_n


def exact_asserted_se(sd0: float, n_prop: float):
    if n_prop <= 0:
        return None
    return sd0 / math.sqrt(n_prop)


def sign_legacy_reference_se(n_prop_sign: float, p: float = SIGN_LEGACY_AGREEMENT):
    """Legacy p=0.76 reference; ONLY this term uses floor(n_prop_sign)."""
    floored = math.floor(n_prop_sign)
    if floored < 1:
        return None
    return math.sqrt(p * (1.0 - p) / floored)


def asserted_se(exact, legacy):
    vals = [v for v in (exact, legacy) if v is not None]
    return max(vals) if vals else None


def sd_star_for(sd0: float, margin: float, max_paired_sd):
    if max_paired_sd is None:
        return None
    return max(sd0, margin * max_paired_sd)


def build_mae_decision_buckets(
    dev_bucket_counts: dict,
    per_candidate_mae: dict,
    n_full: int,
    target_total_n: int,
    sd0: float,
    margin: float,
    legacy_refs: dict,
) -> dict:
    out = {}
    for bucket in BUCKET_ORDER:
        dev_n = dev_bucket_counts[bucket]
        n_prop = n_prop_for(dev_n, target_total_n, n_full)
        exact = exact_asserted_se(sd0, n_prop)
        legacy = legacy_refs[bucket]
        asserted = asserted_se(exact, legacy)
        max_sd, max_sd_c = max_with_argmax(per_candidate_mae, bucket, "sd_d")
        sd_star = sd_star_for(sd0, margin, max_sd)
        calibrated = sd_star / math.sqrt(n_prop) if (sd_star is not None and n_prop > 0) else None
        out[bucket] = {
            "dev_n": dev_n,
            "n_prop": n_prop,
            "exact_asserted_se": exact,
            "legacy_reference_se": legacy,
            "asserted_se": asserted,
            "max_paired_sd": max_sd,
            "max_paired_sd_candidate": max_sd_c,
            "sd_star": sd_star,
            "calibrated_se_planning": calibrated,
            "final_se_formula": "max(asserted_se, sd_star/sqrt(actual_sealed_bucket_n))",
            "sensitivity_ratio_sd_star_over_sd0": (sd_star / sd0) if sd_star is not None else None,
        }
    return out


def build_sign_decision(
    dev_sign_n: int,
    max_paired_sd,
    max_paired_sd_candidate,
    n_full: int,
    target_total_n: int,
    sd0_sign: float,
    margin: float,
) -> dict:
    n_prop_sign = n_prop_for(dev_sign_n, target_total_n, n_full)  # unrounded
    legacy = sign_legacy_reference_se(n_prop_sign)  # floor only here
    exact = exact_asserted_se(sd0_sign, n_prop_sign)  # unrounded n_prop_sign
    asserted = asserted_se(legacy, exact)
    sd_star = sd_star_for(sd0_sign, margin, max_paired_sd)
    calibrated = sd_star / math.sqrt(n_prop_sign) if (sd_star is not None and n_prop_sign > 0) else None
    return {
        "sd0_sign": sd0_sign,
        "sd0_sign_definition": "worst-case 0.5",
        "dev_sign_n": dev_sign_n,
        "n_prop_sign": n_prop_sign,
        "n_prop_sign_definition": "dev_sign_n * target_total_n / dev_total_n (unrounded; exact dev counts)",
        "legacy_reference_se": legacy,
        "legacy_reference_definition": "sqrt(0.76*0.24/floor(n_prop_sign)) — floor applies ONLY to this legacy term",
        "exact_asserted_se": exact,
        "asserted_se": asserted,
        "max_paired_sd": max_paired_sd,
        "max_paired_sd_candidate": max_paired_sd_candidate,
        "sd_star": sd_star,
        "calibrated_se_planning": calibrated,
        "final_se_formula": "max(asserted_se, sd_star/sqrt(actual_sign_n))",
        "runtime_assertions": [
            "final_se >= asserted_se",
            "final_se >= sd0_sign/sqrt(actual_sign_n)",
        ],
        "actual_sign_n": "count of |label| >= 100 rows in the sealed panel at decision time; not known at calibration time",
    }


CANDIDATE_SET_HASH_DEFINITION = (
    "sha256 over the UTF-8 bytes of json.dumps(entries, sort_keys=True, separators=(',', ':')), "
    "where entries is the list of candidate objects {'label','source_commit','binary_sha256'} "
    "sorted by label"
)


def candidate_set_hash(candidates: list[dict]) -> str:
    entries = sorted(
        (
            {
                "label": c["label"],
                "source_commit": c["source_commit"],
                "binary_sha256": c["binary_sha256"],
            }
            for c in candidates
        ),
        key=lambda e: e["label"],
    )
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":"))
    return sha256_text(canonical)


def _recompute_max_sd(per_candidate: dict, bucket: str):
    """Recompute max paired SD from raw per-candidate stats (first wins ties)."""
    best = None
    for label in per_candidate:
        v = per_candidate[label][bucket]["sd_d"]
        if v is None:
            continue
        if best is None or v > best:
            best = v
    return best


def verify_decision_record(doc: dict) -> None:
    """Recompute derived decision values from raw JSON fields and cross-check stored ones.

    Assertions on stored values alone are tautological: the runtime decision tool
    must recompute exact_asserted / SD_star from raw dev_n, max_paired_sd and
    full-precision constants and cross-check the stored values before applying
    floor assertions.  This tool runs the same cross-check on its own output
    before emitting it; any mismatch aborts the run with no JSON.
    """

    def check(cond: bool, what: str) -> None:
        if not cond:
            raise CalibrationError(f"internal cross-check failed: {what}")

    dr = doc["decision_rule"]
    inputs = doc["inputs"]
    dev_counts = doc["dev_counts"]
    target_n = inputs["target_total_n"]
    dev_total = inputs["tsv_rows"]
    sd0 = dr["sd0"]
    margin = dr["margin"]

    if dr["sd0_source"] == "computed":
        check(sd0 == 0.5 * math.sqrt(dev_total), "sd0 is not exactly 0.5*sqrt(dev_total_n)")
    check(dr["sd0_over_margin"] == sd0 / margin, "sd0_over_margin is not sd0/margin")

    for bucket in BUCKET_ORDER:
        stored = dr["mae"]["buckets"][bucket]
        dev_n = dev_counts["buckets"][bucket]
        check(stored["dev_n"] == dev_n, f"mae/{bucket}: dev_n mismatch vs dev_counts")
        n_prop = n_prop_for(dev_n, target_n, dev_total)
        check(stored["n_prop"] == n_prop, f"mae/{bucket}: n_prop mismatch")
        exact = exact_asserted_se(sd0, n_prop)
        check(stored["exact_asserted_se"] == exact, f"mae/{bucket}: exact_asserted_se mismatch")
        asserted = asserted_se(exact, stored["legacy_reference_se"])
        check(stored["asserted_se"] == asserted, f"mae/{bucket}: asserted_se mismatch")
        max_sd = _recompute_max_sd(doc["metrics"]["mae"]["per_candidate"], bucket)
        check(stored["max_paired_sd"] == max_sd, f"mae/{bucket}: max_paired_sd mismatch vs per-candidate stats")
        check(
            doc["metrics"]["mae"]["max_across_candidates"][bucket]["max_sd_d"] == max_sd,
            f"mae/{bucket}: max section mismatch",
        )
        sd_star = sd_star_for(sd0, margin, max_sd)
        check(stored["sd_star"] == sd_star, f"mae/{bucket}: sd_star mismatch")
        calibrated = sd_star / math.sqrt(n_prop) if (sd_star is not None and n_prop > 0) else None
        check(stored["calibrated_se_planning"] == calibrated, f"mae/{bucket}: calibrated_se_planning mismatch")
        ratio = (sd_star / sd0) if sd_star is not None else None
        check(
            stored["sensitivity_ratio_sd_star_over_sd0"] == ratio,
            f"mae/{bucket}: sensitivity ratio mismatch",
        )

    s = dr["sign"]
    dev_sign_n = dev_counts["sign_abs_label_ge_100"]
    check(s["dev_sign_n"] == dev_sign_n, "sign: dev_sign_n mismatch vs dev_counts")
    n_prop_sign = n_prop_for(dev_sign_n, target_n, dev_total)
    check(s["n_prop_sign"] == n_prop_sign, "sign: n_prop_sign mismatch (must be unrounded)")
    legacy = sign_legacy_reference_se(n_prop_sign)
    check(s["legacy_reference_se"] == legacy, "sign: legacy_reference_se mismatch (floor term)")
    exact = exact_asserted_se(s["sd0_sign"], n_prop_sign)
    check(s["exact_asserted_se"] == exact, "sign: exact_asserted_se mismatch (unrounded n_prop_sign)")
    asserted = asserted_se(legacy, exact)
    check(s["asserted_se"] == asserted, "sign: asserted_se mismatch")
    max_sd = _recompute_max_sd(doc["metrics"]["sign"]["per_candidate"], "full")
    check(s["max_paired_sd"] == max_sd, "sign: max_paired_sd mismatch vs per-candidate stats")
    sd_star = sd_star_for(s["sd0_sign"], margin, max_sd)
    check(s["sd_star"] == sd_star, "sign: sd_star mismatch")

    check(dr["rho"]["value"] == 1.0 / math.sqrt(target_n), "rho: value is not 1/sqrt(target_total_n)")
    full = dr["mae"]["buckets"]["full"]
    expected_ratio = (full["sd_star"] / sd0) if full["sd_star"] is not None else None
    check(dr["a7_4"]["sd_star_full_over_sd0"] == expected_ratio, "a7_4: ratio mismatch")


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="paired_se_calibrate.py",
        description="Paired-SE calibration + versioned aggregate provenance record (stdlib only, aggregate JSON only).",
    )
    p.add_argument("--tsv", required=True, help="public dev TSV (headerless, <FEN>\\t<label> per row)")
    p.add_argument("--reference-engine", required=True, help="path to the exact reference (main) engine executable")
    p.add_argument("--reference-commit", required=True, help="source commit of the reference engine (master-supplied)")
    p.add_argument("--reference-label", default="main", help="label for the reference engine (default: main)")
    p.add_argument("--candidate", required=True, action="append", default=[], metavar="LABEL=PATH",
                   help="exact candidate engine with a unique label; repeatable, at least one required")
    p.add_argument("--candidate-commit", action="append", default=[], metavar="LABEL=SHA",
                   help="source commit for a candidate label; repeatable, must cover every candidate")
    p.add_argument("--jobs", type=int, default=DEFAULT_JOBS, choices=[1, MAX_JOBS],
                   help=f"concurrent engine batches per engine (max {MAX_JOBS}; default {DEFAULT_JOBS})")
    p.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE,
                   help=f"positions per engine batch (default {DEFAULT_BATCH_SIZE})")
    p.add_argument("--engine-timeout", type=float, default=DEFAULT_ENGINE_TIMEOUT_SECONDS,
                   help="per-batch engine timeout in seconds (default 600)")
    p.add_argument("--target-n", type=int, default=DEFAULT_TARGET_N,
                   help=f"target total n for scaling (default {DEFAULT_TARGET_N})")
    p.add_argument("--margin", type=float, default=DEFAULT_MARGIN,
                   help=f"flat empirical SD inflation margin (default {DEFAULT_MARGIN}; NOT a universal 95%% UCB)")
    p.add_argument("--sd0-mae", type=float, default=None,
                   help="override SD0 (default: exact 0.5*sqrt(dev_total_n), never rounded down)")
    p.add_argument("--sd0-sign", type=float, default=DEFAULT_SD0_SIGN,
                   help=f"worst-case sign SD0 (default {DEFAULT_SD0_SIGN})")
    p.add_argument("--legacy-reference", action="append", default=[], metavar="BUCKET=SE",
                   help="override a master-supplied legacy reference SE for a bucket; repeatable")
    args = p.parse_args(argv)

    if args.batch_size <= 0:
        p.error("--batch-size must be positive")
    if args.engine_timeout <= 0:
        p.error("--engine-timeout must be positive")
    if args.target_n <= 0:
        p.error("--target-n must be positive")
    if args.margin <= 0:
        p.error("--margin must be positive")
    if args.sd0_mae is not None and args.sd0_mae <= 0:
        p.error("--sd0-mae must be positive")
    if args.sd0_sign <= 0:
        p.error("--sd0-sign must be positive")
    if not args.reference_label.strip():
        p.error("--reference-label must be non-empty")
    if not COMMIT_RE.match(args.reference_commit):
        p.error(f"invalid reference commit {args.reference_commit!r} (expected 7-64 hex chars)")
    args.reference_commit = args.reference_commit.lower()

    candidates = []
    seen = set()
    for spec in args.candidate:
        if "=" not in spec:
            p.error(f"--candidate must be LABEL=PATH, got {spec!r}")
        label, path = spec.split("=", 1)
        label, path = label.strip(), path.strip()
        if not label or not path:
            p.error(f"--candidate must be LABEL=PATH, got {spec!r}")
        if label in seen:
            p.error(f"duplicate candidate label {label!r}")
        if label == args.reference_label:
            p.error(f"candidate label {label!r} collides with the reference label")
        seen.add(label)
        candidates.append((label, path))
    args.candidates = candidates

    commits = {}
    for spec in args.candidate_commit:
        if "=" not in spec:
            p.error(f"--candidate-commit must be LABEL=SHA, got {spec!r}")
        label, sha = spec.split("=", 1)
        label, sha = label.strip(), sha.strip()
        if label not in seen:
            p.error(f"--candidate-commit for unknown candidate label {label!r}")
        if label in commits:
            p.error(f"duplicate --candidate-commit for label {label!r}")
        if not COMMIT_RE.match(sha):
            p.error(f"invalid commit {sha!r} for candidate {label!r} (expected 7-64 hex chars)")
        commits[label] = sha.lower()
    for label, _ in candidates:
        if label not in commits:
            p.error(f"missing --candidate-commit for candidate {label!r}")
    args.candidate_commits = commits

    legacy_refs = dict(DEFAULT_LEGACY_REFERENCE_SE)
    for spec in args.legacy_reference:
        if "=" not in spec:
            p.error(f"--legacy-reference must be BUCKET=SE, got {spec!r}")
        bucket, value_raw = spec.split("=", 1)
        bucket = bucket.strip()
        if bucket not in BUCKET_ORDER:
            p.error(f"unknown bucket {bucket!r} in --legacy-reference (expected one of {BUCKET_ORDER})")
        try:
            value = float(value_raw)
        except ValueError:
            p.error(f"--legacy-reference value for {bucket!r} is not numeric")
        if value < 0:
            p.error(f"--legacy-reference value for {bucket!r} must be >= 0")
        legacy_refs[bucket] = value
    args.legacy_refs = legacy_refs

    for path in [args.reference_engine] + [c[1] for c in candidates]:
        if not os.path.isfile(path):
            p.error(f"engine not found: {path}")
        if not os.access(path, os.X_OK):
            p.error(f"engine is not executable: {path}")
    return args


def build_document(
    args,
    tsv_sha: str,
    n_full: int,
    dev_bucket_counts: dict,
    dev_sign_n: int,
    sd0: float,
    sd0_source: str,
    reference: dict,
    candidates: list[dict],
    mae_per_candidate: dict,
    mae_max: dict,
    sign_per_candidate: dict,
    sign_max: dict,
    mae_decision: dict,
    sign_decision: dict,
    rho_value: float,
    a74_ratio,
) -> dict:
    return {
        "record_type": RECORD_TYPE,
        "schema_version": SCHEMA_VERSION,
        "tool": {
            "name": TOOL_NAME,
            "version": TOOL_VERSION,
            "scorer_sha256": sha256_file(os.path.abspath(__file__)),
        },
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "assumptions": ASSUMPTIONS,
        "inputs": {
            "tsv_path": args.tsv,
            "tsv_sha256": tsv_sha,
            "tsv_rows": n_full,
            "target_total_n": args.target_n,
            "jobs": args.jobs,
            "batch_size": args.batch_size,
            "engine_timeout_seconds": args.engine_timeout,
            "reference": reference,
            "candidates": candidates,
        },
        "dev_counts": {
            "total_rows": n_full,
            "buckets": dev_bucket_counts,
            "sign_abs_label_ge_100": dev_sign_n,
        },
        "candidate_set_sha256": candidate_set_hash(candidates),
        "candidate_set_hash_definition": CANDIDATE_SET_HASH_DEFINITION,
        "bucket_order": BUCKET_ORDER,
        "bucket_definitions": BUCKET_DEFINITIONS,
        "metrics": {
            "mae": {
                "definition": "d_i = |candidate_score_i - label_i| - |reference_score_i - label_i| (cp); positive d_i = candidate has the larger absolute error",
                "per_candidate": mae_per_candidate,
                "max_across_candidates": mae_max,
            },
            "sign": {
                "definition": "on rows with |label| >= 100: A_i = 1 if (reference_score_i > 0) == (label_i > 0) else 0 (main correct), B_i likewise for the candidate, d_i = A_i - B_i in {-1,0,+1}; the paired SD is the sample SD of d_i (NOT the SD of an individual indicator); sign buckets are bucket ∩ {|label| >= 100}, so the equal bucket has n = 0",
                "per_candidate": sign_per_candidate,
                "max_across_candidates": sign_max,
            },
        },
        "decision_rule": {
            "margin": args.margin,
            "margin_provenance": "flat empirical SD inflation margin; heavy-tail bootstrap reached 1.2005; NOT a claimed universal 95% UCB",
            "sd0": sd0,
            "sd0_source": sd0_source,
            "sd0_definition": "0.5*sqrt(dev_total_n) computed at full double precision, never rounded down and never hard-coded; production dev n=46553 gives 107.88072116926175",
            "sd0_over_margin": sd0 / args.margin,
            "master_rule": "SE_used = max(existing model pin, max exact-candidate paired SE); no pin relaxation; no sealed data used in calibration",
            "runtime_recomputation_rule": "before runtime floor assertions, recompute exact_asserted_se and sd_star from raw JSON fields (dev_n, max_paired_sd, full-precision sd0/margin/target_n/dev_total) and cross-check the stored values; assertions on stored values alone are tautological",
            "mae": {
                "formula": "final_SE(bucket) = max(asserted_se(bucket), sd_star(bucket)/sqrt(actual_sealed_bucket_n)); runtime asserts final_SE >= asserted_se and final_SE >= sd0/sqrt(actual_sealed_bucket_n)",
                "n_prop_definition": "dev_bucket_n * target_total_n / dev_total_n (exact dev counts; full bucket has n_prop = target_total_n exactly)",
                "runtime_assertions": [
                    "final_se >= asserted_se",
                    "final_se >= sd0/sqrt(actual_sealed_bucket_n)",
                ],
                "buckets": mae_decision,
            },
            "sign": sign_decision,
            "rho": {
                "formula": "1/sqrt(target_total_n)",
                "value": rho_value,
                "target_n": args.target_n,
                "role": "guard-only yardstick, exactly 1/sqrt(11694) in production (1/sqrt(N) for a fresh target N); NOT a paired estimate — no rigorous paired estimator for Spearman rho differences is implemented or claimed",
            },
            "a7_4": {
                "rule": "if the full pin rises (sd_star_full > sd0), fresh sample sizing scales x(sd_star_full/sd0)^2, MDE scales linearly x(sd_star_full/sd0), and power is RECOMPUTED (not scaled)",
                "fresh_target_n_rule": "for a fresh target N: bucket n = dev_n*N/dev_total_n (dev proportions; production dev_total_n = 46553) and SE_RHO = 1/sqrt(N)",
                "sd_star_full_over_sd0": a74_ratio,
                "reference_points": "master-supplied: at ratio 1.25, power ~0.141 single / ~0.0395 Holm-1",
            },
            "worksheet": {
                "rule": "the decision worksheet must show asserted/calibrated/final SE and sensitivity together with calibration SHA/provenance; a pending or missing calibration JSON hard-aborts any sealed-panel decision; exact values are read from this JSON at full precision — never hardcoded rounded constants"
            },
        },
    }


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        rows, tsv_sha = load_tsv(args.tsv)
        fens = [r[0] for r in rows]
        labels = [r[1] for r in rows]
        memberships = [bucket_membership(r[1], r[2]) for r in rows]
        n_full = len(rows)
        dev_bucket_counts = {b: sum(1 for m in memberships if m[b]) for b in BUCKET_ORDER}
        dev_sign_n = sum(1 for l in labels if abs(l) >= SIGN_MIN_ABS_LABEL)
        if args.sd0_mae is not None:
            sd0 = args.sd0_mae
            sd0_source = "cli-override"
        else:
            sd0 = sd0_for(n_full)
            sd0_source = "computed"

        reference = {
            "label": args.reference_label,
            "role": "main-reference",
            "path": args.reference_engine,
            "source_commit": args.reference_commit,
            "binary_sha256": sha256_file(args.reference_engine),
        }
        reference_scores = run_engine(
            args.reference_engine, fens, args.jobs, args.batch_size, args.engine_timeout
        )
        a_values = [sign_correct(r, l) for r, l in zip(reference_scores, labels)]

        candidates = []
        mae_per_candidate = {}
        sign_per_candidate = {}
        for label, path in args.candidates:
            binary_sha = sha256_file(path)
            candidates.append(
                {
                    "label": label,
                    "path": path,
                    "source_commit": args.candidate_commits[label],
                    "binary_sha256": binary_sha,
                }
            )
            scores = run_engine(path, fens, args.jobs, args.batch_size, args.engine_timeout)
            d_mae = paired_mae_d(scores, reference_scores, labels)
            mae_per_candidate[label] = compute_mae_stats(d_mae, memberships, n_full, args.target_n)
            b_values = [sign_correct(c, l) for c, l in zip(scores, labels)]
            d_sign = [a - b for a, b in zip(a_values, b_values)]
            sign_per_candidate[label] = compute_sign_stats(d_sign, a_values, b_values, memberships, labels)

        mae_max = mae_max_section(mae_per_candidate)
        sign_max = sign_max_section(sign_per_candidate)
        mae_decision = build_mae_decision_buckets(
            dev_bucket_counts, mae_per_candidate, n_full, args.target_n, sd0, args.margin, args.legacy_refs
        )
        sign_decision = build_sign_decision(
            dev_sign_n,
            sign_max["full"]["max_sd_d"],
            sign_max["full"]["max_sd_d_candidate"],
            n_full,
            args.target_n,
            args.sd0_sign,
            args.margin,
        )
        rho_value = 1.0 / math.sqrt(args.target_n)
        sd_star_full = mae_decision["full"]["sd_star"]
        a74_ratio = (sd_star_full / sd0) if sd_star_full is not None else None

        doc = build_document(
            args, tsv_sha, n_full, dev_bucket_counts, dev_sign_n, sd0, sd0_source,
            reference, candidates, mae_per_candidate, mae_max, sign_per_candidate, sign_max,
            mae_decision, sign_decision, rho_value, a74_ratio,
        )
        verify_decision_record(doc)
        json.dump(doc, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    except CalibrationError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except OSError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except Exception as exc:  # clean rc 2 without traceback for unexpected errors
        sys.stderr.write(f"error: unexpected {type(exc).__name__}: {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
