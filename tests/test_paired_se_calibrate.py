"""Synthetic-only stdlib tests for tools/paired_se_calibrate.py.

No test reads ~/data, any real TSV, or any real engine binary: all engines are
fake scripts generated in a temporary directory and all TSVs are synthetic
fixtures.  No sealed/holdout data is touched and no real engine is executed.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import paired_se_calibrate as psc  # noqa: E402

TOOL_PATH = ROOT / "tools" / "paired_se_calibrate.py"


# ---------------------------------------------------------------------------
# Synthetic fixture: 12 positions covering every canonical bucket.
# ---------------------------------------------------------------------------


def make_fen(piece_count: int, piece_char: str) -> str:
    """Structurally valid FEN whose placement field has exactly piece_count pieces."""
    ranks = []
    remaining = piece_count
    for _ in range(8):
        if remaining <= 0:
            ranks.append("8")
            continue
        k = min(8, remaining)
        rank = piece_char * k
        if 8 - k:
            rank += str(8 - k)
        ranks.append(rank)
        remaining -= k
    if remaining > 0:
        raise ValueError("too many pieces")
    return "/".join(ranks) + " w - - 0 1"


POSITIONS = [
    (32, "r", 0),
    (24, "n", 20),
    (20, "b", -80),
    (19, "q", 100),
    (15, "k", 250),
    (10, "P", -499),
    (9, "N", 500),
    (5, "B", -700),
    (22, "Q", 300),
    (12, "K", -300),
    (28, "p", 600),
    (8, "n", 150),
]
FENS = [make_fen(pc, ch) for pc, ch, _ in POSITIONS]
LABELS = [l for _, _, l in POSITIONS]
assert len(set(FENS)) == len(FENS), "fixture FENs must be unique"

# Hard-coded expected bucket membership (independent of psc.bucket_membership).
EXPECTED_MEMBERSHIP = [
    {"full", "equal", "ge20pc"},
    {"full", "equal", "ge20pc"},
    {"full", "equal", "ge20pc"},
    {"full", "100-500", "pc10-19"},
    {"full", "100-500", "pc10-19"},
    {"full", "100-500", "additive_ge300", "pc10-19"},   # label -499: |label| >= 300 too
    {"full", ">=500", "additive_ge300", "lt10pc"},
    {"full", ">=500", "additive_ge300", "lt10pc"},
    {"full", "100-500", "additive_ge300", "ge20pc"},
    {"full", "100-500", "additive_ge300", "pc10-19"},
    {"full", ">=500", "additive_ge300", "ge20pc"},
    {"full", "100-500", "lt10pc"},
]

REF_SCORES = [10, -5, 30, 100, -200, -450, 480, -650, 280, 280, 550, -120]
CAND_A_SCORES = [15, 0, 10, -140, 180, -400, -520, -600, 350, -350, 500, 100]
CAND_B_SCORES = [5, -10, 40, 90, -220, 480, 470, -700, -290, -260, 580, -130]

REF_COMMIT = "1" * 40
CAND_A_COMMIT = "2" * 40
CAND_B_COMMIT = "3" * 40
CANDS = [
    ("candA", CAND_A_SCORES, CAND_A_COMMIT),
    ("candB", CAND_B_SCORES, CAND_B_COMMIT),
]

TARGET_N = 11694
N_FULL = len(FENS)


# ---------------------------------------------------------------------------
# Independent expected-value helpers (statistics module, hard-coded membership).
# ---------------------------------------------------------------------------


def expected_mae_d(cand):
    return [abs(c - l) - abs(r - l) for c, r, l in zip(cand, REF_SCORES, LABELS)]


def sign_correct(score, label):
    return 1 if (score > 0) == (label > 0) else 0


def expected_sign_d(cand):
    return [sign_correct(r, l) - sign_correct(c, l) for c, r, l in zip(cand, REF_SCORES, LABELS)]


def expected_mae_bucket_stats(d_values, target_n=TARGET_N):
    n_full = len(d_values)
    out = {}
    for b in psc.BUCKET_ORDER:
        ds = [d for d, m in zip(d_values, EXPECTED_MEMBERSHIP) if b in m]
        n = len(ds)
        sd = statistics.stdev(ds) if n >= 2 else None
        out[b] = {
            "n": n,
            "mean_d": statistics.mean(ds) if n else None,
            "sd_d": sd,
            "se_dev": sd / math.sqrt(n) if sd is not None else None,
            "se_target": sd / math.sqrt(target_n * n / n_full) if sd is not None else None,
        }
    return out


def expected_sign_bucket_stats(cand):
    d = expected_sign_d(cand)
    a = [sign_correct(r, l) for r, l in zip(REF_SCORES, LABELS)]
    bvals = [sign_correct(c, l) for c, l in zip(cand, LABELS)]
    out = {}
    for b in psc.BUCKET_ORDER:
        idx = [i for i, m in enumerate(EXPECTED_MEMBERSHIP) if b in m and abs(LABELS[i]) >= 100]
        n = len(idx)
        ds = [d[i] for i in idx]
        out[b] = {
            "n": n,
            "mean_d": statistics.mean(ds) if n else None,
            "sd_d": statistics.stdev(ds) if n >= 2 else None,
            "reference_correct_rate": statistics.mean([a[i] for i in idx]) if n else None,
            "candidate_correct_rate": statistics.mean([bvals[i] for i in idx]) if n else None,
        }
    return out


def expected_max_sd(bucket, kind):
    """Max paired SD across candidates in CLI order (first wins ties), None-aware."""
    best = None
    best_label = None
    for label, scores, _ in CANDS:
        if kind == "mae":
            sd = expected_mae_bucket_stats(expected_mae_d(scores))[bucket]["sd_d"]
        else:
            sd = expected_sign_bucket_stats(scores)[bucket]["sd_d"]
        if sd is None:
            continue
        if best is None or sd > best:
            best, best_label = sd, label
    return best, best_label


def assert_bucket_close(tc, actual, expected, keys):
    for k in keys:
        a, e = actual[k], expected[k]
        if e is None:
            tc.assertIsNone(a, msg=f"{k}: expected None, got {a!r}")
        elif k == "n":
            tc.assertEqual(a, e, msg=k)
        else:
            tc.assertIsNotNone(a, msg=f"{k}: expected {e!r}, got None")
            tc.assertAlmostEqual(a, e, delta=1e-9, msg=k)


# ---------------------------------------------------------------------------
# Fake engines (synthetic scripts; never real engines).
# ---------------------------------------------------------------------------


def fake_engine_source(scores_by_fen, mode="ok", sleep_first_line=None, sleep_seconds=0.0):
    lines = [
        "#!/usr/bin/env python3",
        "import os, sys, time",
        "SCORES = " + repr(scores_by_fen),
        "MODE = " + repr(mode),
        "SLEEP_FIRST_LINE = " + repr(sleep_first_line),
        "SLEEP_SECONDS = " + repr(sleep_seconds),
        "def main():",
        "    if '--eval' not in sys.argv:",
        "        sys.stderr.write('missing --eval flag\\n')",
        "        sys.exit(4)",
        "    lines = sys.stdin.read().splitlines()",
        "    log = os.environ.get('FAKE_ENGINE_LOG')",
        "    def log_event(kind):",
        "        if log and lines:",
        "            with open(log, 'a') as lf:",
        "                lf.write(kind + ' ' + os.path.basename(sys.argv[0]) + ' ' + lines[0][:12] + '\\n')",
        "    if MODE == 'fail':",
        "        sys.stderr.write('forced failure\\n')",
        "        sys.exit(1)",
        "    if MODE == 'hang':",
        "        time.sleep(30)",
        "    log_event('begin')",
        "    if SLEEP_FIRST_LINE is not None and lines and lines[0] == SLEEP_FIRST_LINE:",
        "        time.sleep(SLEEP_SECONDS)",
        "    out = []",
        "    for i, line in enumerate(lines):",
        "        if MODE == 'malformed' and i == len(lines) // 2:",
        "            out.append('not-a-number')",
        "            continue",
        "        if MODE == 'errorline' and i == len(lines) // 2:",
        "            out.append('ERROR')",
        "            continue",
        "        if line not in SCORES:",
        "            sys.stderr.write('unknown input line\\n')",
        "            sys.exit(3)",
        "        out.append(repr(SCORES[line]))",
        "    if MODE == 'short' and out:",
        "        out = out[:-1]",
        "    log_event('end')",
        "    sys.stdout.write('\\n'.join(out) + ('\\n' if out else ''))",
        "main()",
        "",
    ]
    return "\n".join(lines)


def make_fake_engine(dirpath, name, scores_by_fen, **kwargs):
    path = Path(dirpath) / name
    path.write_text(fake_engine_source(scores_by_fen, **kwargs), encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def write_tsv(path, fens=FENS, labels=LABELS, header=None):
    with open(path, "w", encoding="utf-8", newline="") as f:
        if header:
            f.write(header + "\n")
        for fen, label in zip(fens, labels):
            f.write(f"{fen}\t{label}\n")


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_cli(*args, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, str(TOOL_PATH), *args], capture_output=True, text=True, env=full_env
    )


def base_args(tsv, ref_engine, cand_engines, extra=()):
    args = [
        "--tsv", str(tsv),
        "--reference-engine", str(ref_engine),
        "--reference-commit", REF_COMMIT,
    ]
    for label, path, commit in cand_engines:
        args += ["--candidate", f"{label}={path}", "--candidate-commit", f"{label}={commit}"]
    args += list(extra)
    return args


# ---------------------------------------------------------------------------
# Unit tests: buckets, statistics, rule helpers, sharding, TSV loading.
# ---------------------------------------------------------------------------


class TestBucketSemantics(unittest.TestCase):
    def test_label_bucket_boundaries(self):
        cases = [
            (0, True, False, False, False),
            (99.999, True, False, False, False),
            (100, False, True, False, False),
            (299.999, False, True, False, False),
            (300, False, True, False, True),
            (499.999, False, True, False, True),
            (500, False, False, True, True),
            (-99.999, True, False, False, False),
            (-100, False, True, False, False),
            (-300, False, True, False, True),
            (-500, False, False, True, True),
            (2000, False, False, True, True),
            (-2000, False, False, True, True),
        ]
        for label, equal, mid, high, additive in cases:
            with self.subTest(label=label):
                m = psc.bucket_membership(label, 16)
                self.assertTrue(m["full"])
                self.assertEqual(m["equal"], equal)
                self.assertEqual(m["100-500"], mid)
                self.assertEqual(m[">=500"], high)
                self.assertEqual(m["additive_ge300"], additive)
                # equal / 100-500 / >=500 form an exact partition of |label|.
                self.assertEqual(sum([m["equal"], m["100-500"], m[">=500"]]), 1)

    def test_piece_bucket_boundaries(self):
        for pieces, geo, mid, low in [
            (0, False, False, True),
            (9, False, False, True),
            (10, False, True, False),
            (19, False, True, False),
            (20, True, False, False),
            (32, True, False, False),
        ]:
            with self.subTest(pieces=pieces):
                m = psc.bucket_membership(0.0, pieces)
                self.assertTrue(m["full"])
                self.assertEqual(m["ge20pc"], geo)
                self.assertEqual(m["pc10-19"], mid)
                self.assertEqual(m["lt10pc"], low)
                self.assertEqual(sum([m["ge20pc"], m["pc10-19"], m["lt10pc"]]), 1)

    def test_piece_count_and_validation(self):
        startpos = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        self.assertEqual(psc.piece_count(startpos, "row"), 32)
        self.assertEqual(psc.piece_count(make_fen(20, "r"), "row"), 20)
        self.assertEqual(psc.piece_count(make_fen(9, "N"), "row"), 9)
        self.assertEqual(psc.piece_count(make_fen(5, "B"), "row"), 5)
        bad_fens = [
            "8/8 w - - 0 1",                      # 2 ranks
            "9/8/8/8/8/8/8/8 w - - 0 1",          # rank sums to 9
            "x8/8/8/8/8/8/8/8 w - - 0 1",         # invalid char
            "",                                    # empty
            "8/8/8/8/8/8/8 w - - 0 1",            # 7 ranks
        ]
        for bad in bad_fens:
            with self.subTest(bad=bad):
                with self.assertRaises(psc.CalibrationError) as ctx:
                    psc.piece_count(bad, "TSV row 7")
                # Error hygiene: row index present, FEN content never echoed.
                self.assertIn("TSV row 7", str(ctx.exception))
                if bad:
                    self.assertNotIn(bad, str(ctx.exception))


class TestStatistics(unittest.TestCase):
    def test_sample_sd_known_values(self):
        self.assertAlmostEqual(psc.sample_sd([1, 2, 3, 4]), math.sqrt(5.0 / 3.0), places=12)
        self.assertAlmostEqual(psc.sample_sd([1, 2, 3, 4]), statistics.stdev([1, 2, 3, 4]), places=12)
        for xs in ([2, 4, 4, 4, 5, 5, 7, 9], [3.5, -2, 7.25, 0, 11], [-1.5, -1.5, 2.5]):
            self.assertAlmostEqual(psc.sample_sd(list(xs)), statistics.stdev(list(xs)), places=12)
        self.assertIsNone(psc.sample_sd([5.0]))
        self.assertIsNone(psc.sample_sd([]))

    def test_mean_and_se_helpers(self):
        self.assertIsNone(psc.mean_of([]))
        self.assertEqual(psc.mean_of([1, 2, 3]), 2.0)
        self.assertEqual(psc.se_at_n(2.0, 4), 1.0)
        self.assertIsNone(psc.se_at_n(None, 4))
        self.assertIsNone(psc.se_at_n(2.0, 1))
        self.assertAlmostEqual(
            psc.se_scaled_to_target(1.5, 4, 10, 11694), 1.5 / math.sqrt(11694 * 4 / 10), places=12
        )
        self.assertIsNone(psc.se_scaled_to_target(1.5, 0, 10, 11694))
        self.assertIsNone(psc.se_scaled_to_target(None, 4, 10, 11694))

    def test_paired_mae_d(self):
        # Hand-computed: |c-l| - |r-l| per position, paired by index.
        self.assertEqual(
            psc.paired_mae_d([10, -20, 30], [5, -25, 30], [0, 0, 10]), [5.0, -5.0, 0.0]
        )
        # Sign convention: candidate farther from the label => positive d.
        self.assertEqual(psc.paired_mae_d([100], [0], [0]), [100.0])
        self.assertEqual(psc.paired_mae_d([0], [100], [0]), [-100.0])

    def test_sign_correct_and_paired_sign_d(self):
        self.assertEqual(psc.sign_correct(5, 100), 1)
        self.assertEqual(psc.sign_correct(-5, 100), 0)
        self.assertEqual(psc.sign_correct(-5, -100), 1)
        self.assertEqual(psc.sign_correct(0, -100), 1)   # (0>0)==False == (-100>0)==False
        self.assertEqual(psc.sign_correct(0, 100), 0)
        # d = A - B with A = main correct, B = candidate correct.
        self.assertEqual(
            psc.paired_sign_d([-140, 180], [100, -200], [100, 250]), [1.0, -1.0]
        )

    def test_sign_paired_sd_is_sd_of_difference(self):
        # The paired SD must be the sample SD of d = A - B in {-1,0,+1}, NOT the
        # SD of an individual indicator (master correction).
        a = [1, 1, 0, 0]
        b = [1, 0, 1, 0]
        d = [x - y for x, y in zip(a, b)]  # [0, 1, -1, 0]
        sd_d = psc.sample_sd(d)
        sd_a = psc.sample_sd(a)
        self.assertAlmostEqual(sd_d, statistics.stdev(d), places=12)
        self.assertNotAlmostEqual(sd_d, sd_a, places=6)  # 0.8165 vs 0.5774
        memberships = [dict.fromkeys(psc.BUCKET_ORDER, False) for _ in range(4)]
        for m in memberships:
            m["full"] = True
        labels = [100.0, 100.0, 100.0, 100.0]
        stats = psc.compute_sign_stats(d, a, b, memberships, labels)
        self.assertAlmostEqual(stats["full"]["sd_d"], sd_d, places=12)
        self.assertAlmostEqual(stats["full"]["reference_correct_rate"], 0.5, places=12)
        self.assertAlmostEqual(stats["full"]["candidate_correct_rate"], 0.5, places=12)
        self.assertAlmostEqual(stats["full"]["mean_d"], 0.0, places=12)

    def test_sd0_exact_and_threshold_computed(self):
        # Exact digits per master correction: 0.5*sqrt(46553) = 107.88072116926175,
        # computed — never hard-coded, never rounded down.
        sd0 = psc.sd0_for(46553)
        self.assertAlmostEqual(sd0, 107.88072116926175, delta=1e-12)
        self.assertGreaterEqual(sd0, 107.8807)  # never rounded down below the pin
        self.assertEqual(sd0, 0.5 * math.sqrt(46553))  # exact double, full precision
        # The 1.25-margin threshold is computed, not hard-coded: 86.3045769354...
        threshold = sd0 / psc.DEFAULT_MARGIN
        self.assertAlmostEqual(threshold, 86.3045769354, delta=1e-9)
        self.assertEqual(threshold, sd0 / 1.25)
        self.assertEqual(psc.DEFAULT_MARGIN, 1.25)
        self.assertEqual(psc.DEFAULT_SD0_SIGN, 0.5)

    def test_n_prop_and_asserted_helpers(self):
        self.assertEqual(psc.n_prop_for(46553, 11694, 46553), 11694.0)  # full bucket exact
        self.assertEqual(psc.n_prop_for(3, 11694, 12), 3 * 11694 / 12)
        self.assertIsNone(psc.exact_asserted_se(1.0, 0.0))
        self.assertEqual(psc.exact_asserted_se(2.0, 4.0), 1.0)
        self.assertEqual(psc.asserted_se(0.5, 1.09), 1.09)
        self.assertEqual(psc.asserted_se(2.0, 1.09), 2.0)
        self.assertEqual(psc.asserted_se(None, 1.09), 1.09)
        self.assertIsNone(psc.asserted_se(None, None))
        self.assertEqual(psc.sd_star_for(107.8807211692, 1.25, 50.0), 107.8807211692)  # floor dominates
        self.assertEqual(psc.sd_star_for(1.0, 1.25, 100.0), 125.0)  # margin dominates
        self.assertIsNone(psc.sd_star_for(1.0, 1.25, None))
        # Production anchor: full-bucket exact asserted SE ~ legacy 0.9976134511.
        sd0 = psc.sd0_for(46553)
        exact_full = psc.exact_asserted_se(sd0, psc.n_prop_for(46553, 11694, 46553))
        self.assertAlmostEqual(exact_full, 0.9976134511, delta=1e-6)

    def test_sign_n_prop_unrounded_vs_floor(self):
        # The SD0_SIGN/sqrt(n_prop_sign) term uses UNROUNDED n_prop_sign; only the
        # legacy p=.76 reference uses floor(n_prop_sign) (master correction).
        n_prop_sign = psc.n_prop_for(9, 11694, 12)  # 8770.5, fractional
        self.assertEqual(n_prop_sign, 8770.5)
        exact = psc.exact_asserted_se(0.5, n_prop_sign)
        self.assertEqual(exact, 0.5 / math.sqrt(8770.5))           # unrounded
        self.assertNotEqual(exact, 0.5 / math.sqrt(8770))           # not floored
        legacy = psc.sign_legacy_reference_se(n_prop_sign)
        self.assertEqual(legacy, math.sqrt(0.76 * 0.24 / 8770))     # floored
        self.assertNotEqual(legacy, math.sqrt(0.76 * 0.24 / 8770.5))
        self.assertIsNone(psc.sign_legacy_reference_se(0.5))        # floor < 1 guard

    def test_sign_legacy_reference_production_anchor(self):
        # Production: dev sign_n = 7632, dev total 46553, target 11694
        # => legacy_reference = sqrt(.76*.24/floor(7632*11694/46553)) = .0097544180
        n_prop_sign = psc.n_prop_for(7632, 11694, 46553)
        self.assertEqual(math.floor(n_prop_sign), 1917)
        legacy = psc.sign_legacy_reference_se(n_prop_sign)
        self.assertAlmostEqual(legacy, 0.0097544180, delta=1e-9)

    def test_compute_mae_stats_nulls(self):
        m0 = dict.fromkeys(psc.BUCKET_ORDER, False)
        m0["full"] = True
        m0["equal"] = True
        m1 = dict.fromkeys(psc.BUCKET_ORDER, False)
        m1["full"] = True
        m1["100-500"] = True
        stats = psc.compute_mae_stats([1.0, 2.0], [m0, m1], 2, 11694)
        self.assertEqual(stats["equal"]["n"], 1)
        self.assertEqual(stats["equal"]["mean_d"], 1.0)
        self.assertIsNone(stats["equal"]["sd_d"])
        self.assertIsNone(stats["equal"]["se_dev"])
        self.assertIsNone(stats["equal"]["se_target"])
        self.assertEqual(stats[">=500"]["n"], 0)
        self.assertIsNone(stats[">=500"]["mean_d"])
        full = stats["full"]
        self.assertEqual(full["n"], 2)
        self.assertAlmostEqual(full["sd_d"], math.sqrt(0.5), places=12)
        self.assertAlmostEqual(full["se_dev"], 0.5, places=12)
        self.assertAlmostEqual(full["se_target"], math.sqrt(0.5) / math.sqrt(11694), places=12)

    def test_candidate_set_hash(self):
        entries = [
            {"label": "candB", "path": "/x/b", "source_commit": CAND_B_COMMIT, "binary_sha256": "bb"},
            {"label": "candA", "path": "/x/a", "source_commit": CAND_A_COMMIT, "binary_sha256": "aa"},
        ]
        h1 = psc.candidate_set_hash(entries)
        h2 = psc.candidate_set_hash(list(reversed(entries)))  # order-independent (sorted by label)
        self.assertEqual(h1, h2)
        canonical = json.dumps(
            [
                {"label": "candA", "source_commit": CAND_A_COMMIT, "binary_sha256": "aa"},
                {"label": "candB", "source_commit": CAND_B_COMMIT, "binary_sha256": "bb"},
            ],
            sort_keys=True,
            separators=(",", ":"),
        )
        self.assertEqual(h1, hashlib.sha256(canonical.encode("utf-8")).hexdigest())


class TestSharding(unittest.TestCase):
    def test_run_engine_restores_original_order(self):
        # Deterministic out-of-order completion: batch 0 blocks until batch 6 ran.
        fens = [f"fen{i}" for i in range(8)]
        release = threading.Event()
        completion = []
        lock = threading.Lock()

        def fake_runner(path, batch):
            start = int(batch[0][3:])
            if start == 0:
                if not release.wait(timeout=15):
                    raise RuntimeError("deadlock in test")
            if start == 6:
                release.set()
            with lock:
                completion.append(start)
            return [float(start + j) for j in range(len(batch))]

        scores = psc.run_engine("fake", fens, jobs=2, batch_size=2, timeout=5, batch_runner=fake_runner)
        self.assertEqual(scores, [float(i) for i in range(8)])  # original order restored
        self.assertEqual(completion, [2, 4, 6, 0])               # completion was out of order

    def test_run_engine_sequential(self):
        fens = [f"fen{i}" for i in range(8)]

        def fake_runner(path, batch):
            start = int(batch[0][3:])
            return [float(start + j) for j in range(len(batch))]

        scores = psc.run_engine("fake", fens, jobs=1, batch_size=3, timeout=5, batch_runner=fake_runner)
        self.assertEqual(scores, [float(i) for i in range(8)])


class TestTsv(unittest.TestCase):
    def test_load_tsv_ok(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "dev.tsv"
            write_tsv(path, FENS[:3], LABELS[:3])
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n")  # blank line is skipped
            rows, digest = psc.load_tsv(str(path))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0][0], FENS[0])
            self.assertEqual(rows[0][1], 0.0)
            self.assertEqual(rows[0][2], 32)
            self.assertEqual(rows[2][2], 20)
            self.assertEqual(digest, sha256_of(path))

    def test_load_tsv_errors(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cases = []

            p = d / "three_col.tsv"
            p.write_text(f"{FENS[0]}\t0\textra\n", encoding="utf-8")
            cases.append((p, "expected exactly 2"))

            p = d / "bad_label.tsv"
            p.write_text(f"{FENS[0]}\tabc\n", encoding="utf-8")
            cases.append((p, "label is not numeric"))

            p = d / "bad_fen.tsv"
            bad_fen = "notafen"
            p.write_text(f"{bad_fen}\t0\n", encoding="utf-8")
            cases.append((p, "FEN"))

            p = d / "empty.tsv"
            p.write_text("\n\n", encoding="utf-8")
            cases.append((p, "no data rows"))

            for path, fragment in cases:
                with self.subTest(path=path.name):
                    with self.assertRaises(psc.CalibrationError) as ctx:
                        psc.load_tsv(str(path))
                    self.assertIn(fragment, str(ctx.exception))
                    self.assertNotIn(FENS[0], str(ctx.exception))  # no row data in errors
            with self.assertRaises(psc.CalibrationError):
                psc.load_tsv(str(d / "missing.tsv"))


# ---------------------------------------------------------------------------
# End-to-end CLI tests with synthetic fake engines.
# ---------------------------------------------------------------------------


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.dir = d
        self.tsv = d / "dev.tsv"
        write_tsv(self.tsv)
        self.ref_engine = make_fake_engine(d, "ref_engine", dict(zip(FENS, REF_SCORES)))
        self.cand_a = make_fake_engine(d, "cand_a", dict(zip(FENS, CAND_A_SCORES)))
        self.cand_b = make_fake_engine(d, "cand_b", dict(zip(FENS, CAND_B_SCORES)))
        self.cands = [("candA", self.cand_a, CAND_A_COMMIT), ("candB", self.cand_b, CAND_B_COMMIT)]

    def run_tool(self, extra=(), env=None, tsv=None, ref=None, cands=None):
        args = base_args(tsv or self.tsv, ref or self.ref_engine, cands or self.cands, extra)
        return run_cli(*args, env=env)

    def run_ok(self, extra=(), **kw):
        proc = self.run_tool(extra, **kw)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    # -- provenance ---------------------------------------------------------

    def test_provenance_record(self):
        doc = self.run_ok()
        self.assertEqual(doc["record_type"], psc.RECORD_TYPE)
        self.assertEqual(doc["schema_version"], 3)
        self.assertEqual(doc["tool"]["name"], "paired_se_calibrate")
        self.assertEqual(doc["tool"]["scorer_sha256"], sha256_of(TOOL_PATH))
        self.assertTrue(doc["generated_at_utc"])
        inputs = doc["inputs"]
        self.assertEqual(inputs["tsv_sha256"], sha256_of(self.tsv))
        self.assertEqual(inputs["tsv_rows"], N_FULL)
        self.assertEqual(inputs["target_total_n"], TARGET_N)
        ref = inputs["reference"]
        self.assertEqual(ref["label"], "main")
        self.assertEqual(ref["role"], "main-reference")
        self.assertEqual(ref["source_commit"], REF_COMMIT)
        self.assertEqual(ref["binary_sha256"], sha256_of(self.ref_engine))
        self.assertEqual([c["label"] for c in inputs["candidates"]], ["candA", "candB"])
        for c, (_, path, commit) in zip(inputs["candidates"], self.cands):
            self.assertEqual(c["source_commit"], commit)
            self.assertEqual(c["binary_sha256"], sha256_of(path))
        # Candidate-set hash: independent recomputation of the pinned definition.
        entries = sorted(
            (
                {"label": c["label"], "source_commit": c["source_commit"], "binary_sha256": c["binary_sha256"]}
                for c in inputs["candidates"]
            ),
            key=lambda e: e["label"],
        )
        canonical = json.dumps(entries, sort_keys=True, separators=(",", ":"))
        self.assertEqual(
            doc["candidate_set_sha256"], hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        )
        self.assertIn("sort_keys=True", doc["candidate_set_hash_definition"])
        self.assertEqual(doc["bucket_order"], psc.BUCKET_ORDER)
        self.assertEqual(len(doc["bucket_order"]), 8)  # full + seven buckets
        self.assertEqual(set(doc["bucket_definitions"].keys()), set(psc.BUCKET_ORDER))
        self.assertGreaterEqual(len(doc["assumptions"]), 10)
        self.assertEqual(doc["dev_counts"]["total_rows"], N_FULL)
        self.assertEqual(doc["dev_counts"]["sign_abs_label_ge_100"], 9)
        for b in psc.BUCKET_ORDER:
            self.assertEqual(
                doc["dev_counts"]["buckets"][b],
                sum(1 for m in EXPECTED_MEMBERSHIP if b in m),
                msg=b,
            )

    # -- MAE metric ---------------------------------------------------------

    def test_mae_results_match_independent_computation(self):
        doc = self.run_ok(extra=["--jobs", "2", "--batch-size", "3"])
        per_cand = doc["metrics"]["mae"]["per_candidate"]
        self.assertEqual(set(per_cand.keys()), {"candA", "candB"})
        for label, scores, _ in CANDS:
            expected = expected_mae_bucket_stats(expected_mae_d(scores))
            for b in psc.BUCKET_ORDER:
                assert_bucket_close(
                    self, per_cand[label][b], expected[b],
                    ["n", "mean_d", "sd_d", "se_dev", "se_target"],
                )

    def test_max_across_candidates(self):
        doc = self.run_ok()
        max_sec = doc["metrics"]["mae"]["max_across_candidates"]
        for b in psc.BUCKET_ORDER:
            exp_sd, exp_sd_label = expected_max_sd(b, "mae")
            self.assertAlmostEqual(max_sec[b]["max_sd_d"], exp_sd, delta=1e-9, msg=b)
            self.assertEqual(max_sec[b]["max_sd_d_candidate"], exp_sd_label, msg=b)
            # max SE fields are consistent with per-candidate values.
            for key in ("max_se_dev", "max_se_target"):
                vals = [
                    doc["metrics"]["mae"]["per_candidate"][label][b][key.replace("max_", "")]
                    for label, _, _ in CANDS
                ]
                vals = [v for v in vals if v is not None]
                self.assertAlmostEqual(max_sec[b][key], max(vals), delta=1e-9, msg=f"{b}/{key}")

    def test_decision_rule_mae_buckets(self):
        doc = self.run_ok()
        dr = doc["decision_rule"]
        sd0 = 0.5 * math.sqrt(N_FULL)
        # SD0 is computed at full precision — never hard-coded, never rounded down.
        self.assertEqual(dr["sd0"], sd0)
        self.assertEqual(dr["sd0_source"], "computed")
        self.assertEqual(dr["margin"], 1.25)
        self.assertEqual(dr["sd0_over_margin"], sd0 / 1.25)  # computed threshold
        self.assertIn("1.2005", dr["margin_provenance"])
        self.assertIn("NOT a claimed universal 95% UCB", dr["margin_provenance"])
        for b in psc.BUCKET_ORDER:
            stored = dr["mae"]["buckets"][b]
            dev_n = sum(1 for m in EXPECTED_MEMBERSHIP if b in m)
            n_prop = dev_n * TARGET_N / N_FULL
            exact = sd0 / math.sqrt(n_prop)
            legacy = psc.DEFAULT_LEGACY_REFERENCE_SE[b]
            asserted = max(exact, legacy)
            max_sd, max_label = expected_max_sd(b, "mae")
            sd_star = max(sd0, 1.25 * max_sd) if max_sd is not None else None
            self.assertEqual(stored["dev_n"], dev_n, msg=b)
            self.assertAlmostEqual(stored["n_prop"], n_prop, delta=1e-9, msg=b)
            self.assertAlmostEqual(stored["exact_asserted_se"], exact, delta=1e-12, msg=b)
            self.assertEqual(stored["legacy_reference_se"], legacy, msg=b)
            self.assertAlmostEqual(stored["asserted_se"], asserted, delta=1e-12, msg=b)
            self.assertAlmostEqual(stored["max_paired_sd"], max_sd, delta=1e-9, msg=b)
            self.assertEqual(stored["max_paired_sd_candidate"], max_label, msg=b)
            self.assertAlmostEqual(stored["sd_star"], sd_star, delta=1e-9, msg=b)
            self.assertAlmostEqual(stored["calibrated_se_planning"], sd_star / math.sqrt(n_prop), delta=1e-9, msg=b)
            self.assertAlmostEqual(stored["sensitivity_ratio_sd_star_over_sd0"], sd_star / sd0, delta=1e-9, msg=b)
            self.assertIn("actual_sealed_bucket_n", stored["final_se_formula"])
        # Full bucket: n_prop == target n exactly.
        self.assertEqual(dr["mae"]["buckets"]["full"]["n_prop"], float(TARGET_N))
        self.assertIn("final_se >= asserted_se", dr["mae"]["runtime_assertions"][0])
        self.assertIn("sd0/sqrt(actual_sealed_bucket_n)", dr["mae"]["runtime_assertions"][1])

    # -- sign metric --------------------------------------------------------

    def test_sign_metric(self):
        doc = self.run_ok()
        sign = doc["metrics"]["sign"]
        self.assertIn("sample SD of d_i", sign["definition"])
        self.assertIn("NOT the SD of an individual indicator", sign["definition"])
        per_cand = sign["per_candidate"]
        for label, scores, _ in CANDS:
            expected = expected_sign_bucket_stats(scores)
            for b in psc.BUCKET_ORDER:
                assert_bucket_close(
                    self, per_cand[label][b], expected[b],
                    ["n", "mean_d", "sd_d", "reference_correct_rate", "candidate_correct_rate"],
                )
        # Anchors on the full sign bucket (|label| >= 100 => 9 rows).
        a_full = per_cand["candA"]["full"]
        self.assertEqual(a_full["n"], 9)
        self.assertAlmostEqual(a_full["mean_d"], -1.0 / 9.0, delta=1e-12)
        self.assertAlmostEqual(a_full["reference_correct_rate"], 6.0 / 9.0, delta=1e-12)
        self.assertAlmostEqual(a_full["candidate_correct_rate"], 7.0 / 9.0, delta=1e-12)
        b_full = per_cand["candB"]["full"]
        self.assertAlmostEqual(b_full["mean_d"], 1.0 / 9.0, delta=1e-12)
        # The paired SD is the SD of d = A - B, not of an individual indicator:
        # SD(A) on this bucket is exactly 0.5, SD(d_A) is not.
        d_a = expected_sign_d(CAND_A_SCORES)
        idx = [i for i in range(N_FULL) if abs(LABELS[i]) >= 100]
        sd_d = statistics.stdev([d_a[i] for i in idx])
        sd_a = statistics.stdev([sign_correct(REF_SCORES[i], LABELS[i]) for i in idx])
        self.assertAlmostEqual(sd_a, 0.5, delta=1e-12)
        self.assertAlmostEqual(a_full["sd_d"], sd_d, delta=1e-12)
        self.assertNotAlmostEqual(a_full["sd_d"], sd_a, places=6)
        # equal bucket has n = 0 for the sign metric (bucket ∩ |label|>=100).
        self.assertEqual(per_cand["candA"]["equal"]["n"], 0)
        self.assertIsNone(per_cand["candA"]["equal"]["sd_d"])
        # ge20pc sign bucket: only positions 9 and 11 qualify => n = 2.
        self.assertEqual(per_cand["candA"]["ge20pc"]["n"], 2)
        # max across candidates per bucket (full + all seven buckets).
        for b in psc.BUCKET_ORDER:
            exp_sd, exp_label = expected_max_sd(b, "sign")
            got = sign["max_across_candidates"][b]
            if exp_sd is None:
                self.assertIsNone(got["max_sd_d"], msg=b)
            else:
                self.assertAlmostEqual(got["max_sd_d"], exp_sd, delta=1e-9, msg=b)
                self.assertEqual(got["max_sd_d_candidate"], exp_label, msg=b)

    def test_decision_rule_sign(self):
        doc = self.run_ok()
        s = doc["decision_rule"]["sign"]
        self.assertEqual(s["sd0_sign"], 0.5)
        self.assertEqual(s["dev_sign_n"], 9)
        n_prop_sign = 9 * TARGET_N / N_FULL  # 8770.5 — unrounded
        self.assertEqual(s["n_prop_sign"], n_prop_sign)
        legacy = math.sqrt(0.76 * 0.24 / math.floor(n_prop_sign))  # floor ONLY here
        exact = 0.5 / math.sqrt(n_prop_sign)                        # unrounded
        self.assertEqual(s["legacy_reference_se"], legacy)
        self.assertEqual(s["exact_asserted_se"], exact)
        self.assertNotEqual(s["exact_asserted_se"], 0.5 / math.sqrt(math.floor(n_prop_sign)))
        self.assertEqual(s["asserted_se"], max(legacy, exact))
        max_sd, max_label = expected_max_sd("full", "sign")
        self.assertAlmostEqual(s["max_paired_sd"], max_sd, delta=1e-9)
        self.assertEqual(s["max_paired_sd_candidate"], max_label)
        sd_star = max(0.5, 1.25 * max_sd)
        self.assertAlmostEqual(s["sd_star"], sd_star, delta=1e-9)
        self.assertAlmostEqual(s["calibrated_se_planning"], sd_star / math.sqrt(n_prop_sign), delta=1e-9)
        self.assertIn("actual_sign_n", s["final_se_formula"])
        self.assertIn("final_se >= asserted_se", s["runtime_assertions"][0])
        self.assertIn("sd0_sign/sqrt(actual_sign_n)", s["runtime_assertions"][1])
        self.assertIn("floor", s["legacy_reference_definition"])

    # -- rho / A7.4 / worksheet rules ----------------------------------------

    def test_se_rho_guard_only(self):
        doc = self.run_ok()
        rho = doc["decision_rule"]["rho"]
        self.assertEqual(rho["formula"], "1/sqrt(target_total_n)")
        self.assertEqual(rho["value"], 1.0 / math.sqrt(TARGET_N))  # exactly 1/sqrt(11694)
        self.assertEqual(rho["target_n"], TARGET_N)
        self.assertIn("guard-only", rho["role"])
        self.assertIn("NOT a paired estimate", rho["role"])
        self.assertIn("1/sqrt(N)", rho["role"])  # fresh target N
        # No computed rho metric anywhere: we did not invent a paired estimate.
        self.assertNotIn("rho", doc["metrics"])
        self.assertEqual(set(doc["metrics"].keys()), {"mae", "sign"})

    def test_a7_4_and_worksheet_rules(self):
        doc = self.run_ok()
        dr = doc["decision_rule"]
        a74 = dr["a7_4"]
        sd0 = dr["sd0"]
        sd_star_full = dr["mae"]["buckets"]["full"]["sd_star"]
        self.assertEqual(a74["sd_star_full_over_sd0"], sd_star_full / sd0)
        self.assertIn("^2", a74["rule"])            # sizing scales quadratically
        self.assertIn("RECOMPUTED", a74["rule"])     # power recomputed, not scaled
        self.assertIn("MDE scales linearly", a74["rule"])
        self.assertIn("dev_n*N/dev_total_n", a74["fresh_target_n_rule"])
        self.assertIn("1/sqrt(N)", a74["fresh_target_n_rule"])
        self.assertIn("0.141", a74["reference_points"])
        self.assertIn("0.0395", a74["reference_points"])
        ws = dr["worksheet"]["rule"]
        self.assertIn("asserted/calibrated/final", ws)
        self.assertIn("sensitivity", ws)
        self.assertIn("SHA/provenance", ws)
        self.assertIn("hard-aborts", ws)
        self.assertIn("never hardcoded rounded constants", ws)
        self.assertIn("recompute", dr["runtime_recomputation_rule"])
        self.assertIn("tautological", dr["runtime_recomputation_rule"])
        self.assertIn("no pin relaxation", dr["master_rule"])

    # -- cross-check ----------------------------------------------------------

    def test_verify_decision_record_crosscheck(self):
        doc = self.run_ok()
        psc.verify_decision_record(doc)  # clean record passes
        tamper_cases = [
            ("decision_rule", "mae", "buckets", "full", "asserted_se"),
            ("decision_rule", "mae", "buckets", "full", "sd_star"),
            ("decision_rule", "mae", "buckets", "equal", "exact_asserted_se"),
            ("decision_rule", "mae", "buckets", "full", "max_paired_sd"),
            ("decision_rule", "sign", "asserted_se"),
            ("decision_rule", "sign", "sd_star"),
            ("decision_rule", "sign", "n_prop_sign"),
            ("decision_rule", "sd0_over_margin",),
            ("decision_rule", "rho", "value"),
            ("decision_rule", "a7_4", "sd_star_full_over_sd0"),
            ("dev_counts", "buckets", "full"),
            ("dev_counts", "sign_abs_label_ge_100"),
        ]
        for path in tamper_cases:
            with self.subTest(path=path):
                bad = copy.deepcopy(doc)
                node = bad
                for key in path[:-1]:
                    node = node[key]
                leaf = path[-1]
                if isinstance(node[leaf], (int, float)):
                    node[leaf] = node[leaf] + 1.0
                else:
                    node[leaf] = 999999
                with self.assertRaises(psc.CalibrationError):
                    psc.verify_decision_record(bad)

    # -- constants / scaling --------------------------------------------------

    def test_custom_constants(self):
        doc = self.run_ok(extra=[
            "--margin", "2.0",
            "--sd0-mae", "50.0",
            "--sd0-sign", "0.7",
            "--legacy-reference", "full=123.0",
            "--legacy-reference", "equal=5.5",
        ])
        dr = doc["decision_rule"]
        self.assertEqual(dr["margin"], 2.0)
        self.assertEqual(dr["sd0"], 50.0)
        self.assertEqual(dr["sd0_source"], "cli-override")
        self.assertEqual(dr["sd0_over_margin"], 25.0)
        self.assertEqual(dr["sign"]["sd0_sign"], 0.7)
        self.assertEqual(dr["mae"]["buckets"]["full"]["legacy_reference_se"], 123.0)
        self.assertEqual(dr["mae"]["buckets"]["equal"]["legacy_reference_se"], 5.5)
        self.assertEqual(dr["mae"]["buckets"]["100-500"]["legacy_reference_se"], 2.89)  # default kept
        # sd_star uses the custom margin and sd0.
        max_sd, _ = expected_max_sd("full", "mae")
        self.assertAlmostEqual(dr["mae"]["buckets"]["full"]["sd_star"], max(50.0, 2.0 * max_sd), delta=1e-9)
        max_sd_sign, _ = expected_max_sd("full", "sign")
        self.assertAlmostEqual(dr["sign"]["sd_star"], max(0.7, 2.0 * max_sd_sign), delta=1e-9)
        psc.verify_decision_record(doc)

    def test_target_n_scaling(self):
        doc1 = self.run_ok(extra=["--target-n", "11694"])
        doc2 = self.run_ok(extra=["--target-n", "2000"])
        self.assertEqual(doc2["inputs"]["target_total_n"], 2000)
        self.assertEqual(doc2["decision_rule"]["rho"]["value"], 1.0 / math.sqrt(2000))
        for label, scores, _ in CANDS:
            e1 = expected_mae_bucket_stats(expected_mae_d(scores), 11694)
            e2 = expected_mae_bucket_stats(expected_mae_d(scores), 2000)
            for b in psc.BUCKET_ORDER:
                if e1[b]["sd_d"] is None:
                    continue
                got1 = doc1["metrics"]["mae"]["per_candidate"][label][b]["se_target"]
                got2 = doc2["metrics"]["mae"]["per_candidate"][label][b]["se_target"]
                self.assertAlmostEqual(got1, e1[b]["se_target"], delta=1e-9, msg=f"{label}/{b}")
                self.assertAlmostEqual(got2, e2[b]["se_target"], delta=1e-9, msg=f"{label}/{b}")
                self.assertAlmostEqual(got1 / got2, math.sqrt(2000 / 11694), delta=1e-9, msg=f"{label}/{b}")
                # n_prop scales with the target.
                dev_n = e1[b]["n"]
                self.assertAlmostEqual(
                    doc2["decision_rule"]["mae"]["buckets"][b]["n_prop"], dev_n * 2000 / N_FULL, delta=1e-9
                )

    # -- sharding order restoration (real subprocesses) -----------------------

    def test_sharding_order_restoration_e2e(self):
        log = self.dir / "engine.log"
        sleeper = make_fake_engine(
            self.dir, "cand_a_slow", dict(zip(FENS, CAND_A_SCORES)),
            sleep_first_line=FENS[0], sleep_seconds=1.0,
        )
        cands = [("candA", sleeper, CAND_A_COMMIT), ("candB", self.cand_b, CAND_B_COMMIT)]
        proc = self.run_tool(
            extra=["--jobs", "2", "--batch-size", "3"],
            env={"FAKE_ENGINE_LOG": str(log)},
            cands=cands,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        doc = json.loads(proc.stdout)
        # Results are identical to the correctly-ordered computation.
        for label, scores, _ in CANDS:
            expected = expected_mae_bucket_stats(expected_mae_d(scores))
            for b in psc.BUCKET_ORDER:
                assert_bucket_close(
                    self, doc["metrics"]["mae"]["per_candidate"][label][b], expected[b],
                    ["n", "mean_d", "sd_d", "se_dev", "se_target"],
                )
        # The log proves out-of-order completion really happened. Engines run
        # sequentially, so inspect the sleeper engine's own batch events:
        # its first batch (marker) started first but finished LAST.
        events = [l.split(" ") for l in log.read_text().splitlines() if l.strip()]
        # each event: [kind, engine_basename, batch_first_fen_prefix]
        self.assertEqual(len([e for e in events if e[0] == "begin"]), 12)  # 3 engines x 4 batches
        sleeper = [e for e in events if e[1] == "cand_a_slow"]
        begins = [e[2] for e in sleeper if e[0] == "begin"]
        ends = [e[2] for e in sleeper if e[0] == "end"]
        self.assertEqual(len(begins), 4)
        self.assertEqual(len(ends), 4)
        marker = FENS[0][:12]
        self.assertIn(marker, begins)
        self.assertEqual(ends[-1], marker)   # sleeping first batch finished last
        self.assertNotEqual(ends[0], marker)

    # -- error aborts ----------------------------------------------------------

    def test_error_aborts(self):
        d = self.dir

        def expect_abort(proc, fragment):
            self.assertNotEqual(proc.returncode, 0, msg=f"expected abort, got rc=0: {proc.stdout[:200]}")
            self.assertEqual(proc.stdout.strip(), "", msg="no JSON may be emitted on abort")
            self.assertIn(fragment, proc.stderr)

        # Engine failure modes.
        fail = make_fake_engine(d, "e_fail", dict(zip(FENS, CAND_A_SCORES)), mode="fail")
        expect_abort(self.run_tool(cands=[("candA", fail, CAND_A_COMMIT)]), "returncode 1")
        short = make_fake_engine(d, "e_short", dict(zip(FENS, CAND_A_SCORES)), mode="short")
        expect_abort(self.run_tool(cands=[("candA", short, CAND_A_COMMIT)]), "count mismatch")
        malformed = make_fake_engine(d, "e_malformed", dict(zip(FENS, CAND_A_SCORES)), mode="malformed")
        expect_abort(self.run_tool(cands=[("candA", malformed, CAND_A_COMMIT)]), "malformed")
        errorline = make_fake_engine(d, "e_errorline", dict(zip(FENS, CAND_A_SCORES)), mode="errorline")
        expect_abort(self.run_tool(cands=[("candA", errorline, CAND_A_COMMIT)]), "malformed")
        hang = make_fake_engine(d, "e_hang", dict(zip(FENS, CAND_A_SCORES)), mode="hang")
        expect_abort(
            self.run_tool(extra=["--engine-timeout", "1"], cands=[("candA", hang, CAND_A_COMMIT)]),
            "timed out",
        )
        unknown = make_fake_engine(d, "e_unknown", dict(zip(FENS[:-1], CAND_A_SCORES[:-1])))
        expect_abort(self.run_tool(cands=[("candA", unknown, CAND_A_COMMIT)]), "returncode 3")
        # Reference engine failure aborts before candidates.
        expect_abort(self.run_tool(ref=fail), "returncode 1")
        # Missing --eval flag contract (fake exits 4) also aborts via returncode.
        noeval = make_fake_engine(d, "e_noeval", dict(zip(FENS, CAND_A_SCORES)))
        src = Path(noeval).read_text().replace("if '--eval' not in sys.argv:", "if True:")
        Path(noeval).write_text(src)
        Path(noeval).chmod(0o755)
        expect_abort(self.run_tool(cands=[("candA", noeval, CAND_A_COMMIT)]), "returncode 4")

        # TSV input errors.
        bad_label = d / "bad_label.tsv"
        bad_label.write_text(f"{FENS[0]}\tabc\n", encoding="utf-8")
        expect_abort(self.run_tool(tsv=bad_label), "label is not numeric")
        bad_fen = d / "bad_fen.tsv"
        bad_fen.write_text(f"notafen\t0\n", encoding="utf-8")
        expect_abort(self.run_tool(tsv=bad_fen), "FEN")
        three_col = d / "three_col.tsv"
        three_col.write_text(f"{FENS[0]}\t0\tx\n", encoding="utf-8")
        expect_abort(self.run_tool(tsv=three_col), "expected exactly 2")

        # Argument errors.
        expect_abort(self.run_tool(extra=["--jobs", "3"]), "invalid choice")
        expect_abort(self.run_tool(extra=["--margin", "0"]), "--margin must be positive")
        expect_abort(self.run_tool(extra=["--sd0-sign", "-1"]), "--sd0-sign must be positive")
        expect_abort(self.run_tool(extra=["--sd0-mae", "-5"]), "--sd0-mae must be positive")
        expect_abort(self.run_tool(extra=["--legacy-reference", "bogus=1"]), "unknown bucket")
        expect_abort(
            self.run_tool(cands=[("candA", self.cand_a, CAND_A_COMMIT), ("candA", self.cand_b, CAND_B_COMMIT)]),
            "duplicate candidate label",
        )
        expect_abort(
            self.run_tool(cands=[("main", self.cand_a, CAND_A_COMMIT)]), "collides with the reference label"
        )
        # Missing / orphan / malformed commits.
        args = base_args(self.tsv, self.ref_engine, [("candA", self.cand_a, CAND_A_COMMIT)])
        args = [a for a in args if a != f"candA={CAND_A_COMMIT}"]  # drop the commit flag value+flag
        # rebuild without --candidate-commit entirely:
        args = [
            "--tsv", str(self.tsv), "--reference-engine", self.ref_engine,
            "--reference-commit", REF_COMMIT, "--candidate", f"candA={self.cand_a}",
        ]
        expect_abort(run_cli(*args), "missing --candidate-commit")
        args = base_args(self.tsv, self.ref_engine, self.cands) + ["--candidate-commit", f"ghost={'9' * 40}"]
        expect_abort(run_cli(*args), "unknown candidate label")
        args = base_args(self.tsv, self.ref_engine, [("candA", self.cand_a, "xyz")])
        expect_abort(run_cli(*args), "invalid commit")
        # Engine path errors.
        expect_abort(self.run_tool(ref=str(d / "missing_engine")), "not found")
        nonexec = d / "nonexec"
        nonexec.write_text("#!/bin/sh\n", encoding="utf-8")
        nonexec.chmod(0o644)
        expect_abort(self.run_tool(ref=str(nonexec)), "not executable")

    # -- aggregate-only output -------------------------------------------------

    def test_aggregate_only_output(self):
        doc = self.run_ok(extra=["--jobs", "2", "--batch-size", "5"])
        validate_aggregate_only(self, doc, FENS)

    def test_unexpected_error_clean_rc2(self):
        # Invalid UTF-8 in the TSV must abort cleanly: rc 2, no traceback.
        bad = Path(self.tmp.name) / "bad_utf8.tsv"
        bad.write_bytes(b"\xff\xfe\x00\x01not-utf8\n")
        proc = self.run_tool(tsv=bad)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout.strip(), "")
        self.assertTrue(proc.stderr.startswith("error:"), msg=proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_determinism(self):
        doc1 = self.run_ok(extra=["--jobs", "2", "--batch-size", "3"])
        doc2 = self.run_ok(extra=["--jobs", "2", "--batch-size", "3"])
        for doc in (doc1, doc2):
            doc.pop("generated_at_utc")
        self.assertEqual(doc1, doc2)

    def test_stdlib_only(self):
        tree = ast.parse(TOOL_PATH.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    imported.add(a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        self.assertEqual(imported - stdlib, set(), msg=f"non-stdlib imports: {imported - stdlib}")


# ---------------------------------------------------------------------------
# Aggregate-only schema validator.
# ---------------------------------------------------------------------------

TOP_KEYS = {
    "record_type", "schema_version", "tool", "generated_at_utc", "assumptions", "inputs",
    "dev_counts", "candidate_set_sha256", "candidate_set_hash_definition", "bucket_order",
    "bucket_definitions", "metrics", "decision_rule",
}


def validate_aggregate_only(tc, doc, fens):
    tc.assertEqual(set(doc.keys()), TOP_KEYS)
    tc.assertEqual(set(doc["tool"].keys()), {"name", "version", "scorer_sha256"})
    tc.assertEqual(
        set(doc["inputs"].keys()),
        {"tsv_path", "tsv_sha256", "tsv_rows", "target_total_n", "jobs", "batch_size",
         "engine_timeout_seconds", "reference", "candidates"},
    )
    tc.assertEqual(
        set(doc["inputs"]["reference"].keys()),
        {"label", "role", "path", "source_commit", "binary_sha256"},
    )
    for c in doc["inputs"]["candidates"]:
        tc.assertEqual(set(c.keys()), {"label", "path", "source_commit", "binary_sha256"})
    tc.assertEqual(set(doc["dev_counts"].keys()), {"total_rows", "buckets", "sign_abs_label_ge_100"})
    tc.assertEqual(set(doc["dev_counts"]["buckets"].keys()), set(psc.BUCKET_ORDER))
    tc.assertEqual(set(doc["metrics"].keys()), {"mae", "sign"})
    mae = doc["metrics"]["mae"]
    tc.assertEqual(set(mae.keys()), {"definition", "per_candidate", "max_across_candidates"})
    for label, buckets in mae["per_candidate"].items():
        tc.assertEqual(set(buckets.keys()), set(psc.BUCKET_ORDER))
        for b, entry in buckets.items():
            tc.assertEqual(set(entry.keys()), {"n", "mean_d", "sd_d", "se_dev", "se_target"})
            tc.assertIsInstance(entry["n"], int)
    for b, entry in mae["max_across_candidates"].items():
        tc.assertEqual(
            set(entry.keys()),
            {"max_sd_d", "max_sd_d_candidate", "max_se_dev", "max_se_dev_candidate",
             "max_se_target", "max_se_target_candidate"},
        )
    sign = doc["metrics"]["sign"]
    tc.assertEqual(set(sign.keys()), {"definition", "per_candidate", "max_across_candidates"})
    for label, buckets in sign["per_candidate"].items():
        tc.assertEqual(set(buckets.keys()), set(psc.BUCKET_ORDER))
        for b, entry in buckets.items():
            tc.assertEqual(
                set(entry.keys()),
                {"n", "mean_d", "sd_d", "reference_correct_rate", "candidate_correct_rate"},
            )
    for b, entry in sign["max_across_candidates"].items():
        tc.assertEqual(set(entry.keys()), {"max_sd_d", "max_sd_d_candidate"})
    dr = doc["decision_rule"]
    tc.assertEqual(
        set(dr.keys()),
        {"margin", "margin_provenance", "sd0", "sd0_source", "sd0_definition", "sd0_over_margin",
         "master_rule", "runtime_recomputation_rule", "mae", "sign", "rho", "a7_4", "worksheet"},
    )
    tc.assertEqual(
        set(dr["mae"].keys()), {"formula", "n_prop_definition", "runtime_assertions", "buckets"}
    )
    for b, entry in dr["mae"]["buckets"].items():
        tc.assertEqual(
            set(entry.keys()),
            {"dev_n", "n_prop", "exact_asserted_se", "legacy_reference_se", "asserted_se",
             "max_paired_sd", "max_paired_sd_candidate", "sd_star", "calibrated_se_planning",
             "final_se_formula", "sensitivity_ratio_sd_star_over_sd0"},
        )
    tc.assertEqual(
        set(dr["sign"].keys()),
        {"sd0_sign", "sd0_sign_definition", "dev_sign_n", "n_prop_sign", "n_prop_sign_definition",
         "legacy_reference_se", "legacy_reference_definition", "exact_asserted_se", "asserted_se",
         "max_paired_sd", "max_paired_sd_candidate", "sd_star", "calibrated_se_planning",
         "final_se_formula", "runtime_assertions", "actual_sign_n"},
    )
    tc.assertEqual(set(dr["rho"].keys()), {"formula", "value", "target_n", "role"})
    tc.assertEqual(
        set(dr["a7_4"].keys()),
        {"rule", "fresh_target_n_rule", "sd_star_full_over_sd0", "reference_points"},
    )
    tc.assertEqual(set(dr["worksheet"].keys()), {"rule"})
    tc.assertEqual(set(doc["bucket_definitions"].keys()), set(psc.BUCKET_ORDER))
    tc.assertEqual(doc["bucket_order"], list(psc.BUCKET_ORDER))

    # Generic walks: no FEN strings anywhere, no per-position numeric arrays.
    raw = json.dumps(doc)
    for fen in fens:
        tc.assertNotIn(fen, raw, msg="per-position FEN leaked into output")

    numeric_leaves = [0]

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                tc.assertIsInstance(k, str)
                walk(v)
        elif isinstance(node, list):
            if node and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in node):
                tc.fail(f"per-position numeric array leaked: {node[:5]}...")
            for v in node:
                walk(v)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            numeric_leaves[0] += 1

    walk(doc)
    tc.assertLess(numeric_leaves[0], 1000, msg="too many numeric leaves for an aggregate record")


if __name__ == "__main__":
    unittest.main()
