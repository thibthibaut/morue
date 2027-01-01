#!/usr/bin/env python3
"""Programmatic synthetic tests for g1_compare_d6.py (no engine/real data).

Every suite, log, and engine file is generated in a temporary directory. The
"engine" files are inert byte strings used only for SHA-256 binding; neither
they nor any real engine is ever executed. All 396 rows and 398 log lines are
constructed programmatically for each case.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
COMPARATOR = HERE / "g1_compare_d6.py"
HEADER = "fen\tdepth\tscore_kind\tscore\tnodes\tbestmove\twall_s"
N = 396


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fen(index):
    turn = "w" if index % 2 == 0 else "b"
    return f"4k3/8/8/8/8/8/8/4K3 {turn} - - 0 {index + 1}"


def row(**changes):
    result = {
        "depth": "6", "kind": "cp", "score": "100", "nodes": "100",
        "bestmove": "e2e4", "wall": "0.001000",
    }
    for key, value in changes.items():
        result[key] = str(value)
    return result


def rows():
    return [row() for _ in range(N)]


def log_bytes(suite_lines, suite_bytes, engine_bytes, data_rows, depth=6):
    lines = [HEADER]
    for index, item in enumerate(data_rows):
        lines.append(
            f"{suite_lines[index]}\t{item['depth']}\t{item['kind']}\t"
            f"{item['score']}\t{item['nodes']}\t{item['bestmove']}\t{item['wall']}"
        )
    lines.append(
        f"# G1-D6-COMPLETE rows={N} suite_sha256={sha(suite_bytes)} "
        f"engine_sha256={sha(engine_bytes)} depth={depth}"
    )
    return ("\n".join(lines) + "\n").encode("utf-8")


EXPECTED_KEYS = [
    "comparator", "comparator_sha256", "argv_json",
    "candidate_log_sha256", "reference_log_sha256", "suite_sha256",
    "candidate_engine_sha256", "reference_engine_sha256",
    "depth", "flip_threshold_cp", "delta_count_threshold_cp",
    "mean_signed_bar_cp", "nps_bar_pct", "nps_mode",
    "n_cp_cp", "n_mate_mate", "n_mate_cp", "n_cp_mate",
    "n_mate_mate_ok", "n_mate_mate_score_mismatch",
    "n_mate_mate_bestmove_mismatch", "n_mate_depth_diff",
    "mean_signed", "mean_abs", "n_delta_gt_50",
    "n_flip_eligible", "n_flip", "n_bestmove_diff_below_threshold",
    "nps_candidate", "nps_reference", "nps_regression",
    "nps_candidate_row_min", "nps_candidate_row_mean", "nps_candidate_row_max",
    "nps_reference_row_min", "nps_reference_row_mean", "nps_reference_row_max",
    "nps_candidate_cp_cp", "nps_reference_cp_cp", "nps_cp_cp_regression",
    "violations", "flags", "verdict",
]


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.suite_path = self.root / "suite.fens"
        self.candidate_log = self.root / "candidate.tsv"
        self.reference_log = self.root / "reference.tsv"
        self.candidate_engine = self.root / "candidate-engine.bin"
        self.reference_engine = self.root / "reference-engine.bin"
        self.counter = 0
        self.reset_case()

    def tearDown(self):
        self._tmp.cleanup()

    def reset_case(self):
        self.suite_lines = [fen(i) for i in range(N)]
        self.candidate_rows = rows()
        self.reference_rows = rows()
        self.candidate_engine.write_bytes(b"synthetic candidate engine\x00\x01")
        self.reference_engine.write_bytes(b"synthetic reference engine\x00\x02")
        self.write_inputs()

    def write_inputs(self):
        suite_bytes = ("\n".join(self.suite_lines) + "\n").encode("utf-8")
        self.suite_path.write_bytes(suite_bytes)
        self.suite_sha = sha(suite_bytes)
        self.candidate_log.write_bytes(log_bytes(
            self.suite_lines, suite_bytes, self.candidate_engine.read_bytes(),
            self.candidate_rows))
        self.reference_log.write_bytes(log_bytes(
            self.suite_lines, suite_bytes, self.reference_engine.read_bytes(),
            self.reference_rows))

    def make_argv(self, out, mode="flag", expect_sha=None):
        return [
            sys.executable, str(COMPARATOR),
            "--candidate-log", str(self.candidate_log),
            "--reference-log", str(self.reference_log),
            "--suite", str(self.suite_path),
            "--expect-suite-sha256", expect_sha or self.suite_sha,
            "--candidate-engine", str(self.candidate_engine),
            "--reference-engine", str(self.reference_engine),
            "--depth", "6",
            "--flip-threshold-cp", "300",
            "--delta-count-threshold-cp", "50",
            "--mean-signed-bar-cp", "5",
            "--nps-bar-pct", "3",
            "--nps-mode", mode,
            "--out", str(out),
        ]

    def run_argv(self, argv):
        return subprocess.run(argv, capture_output=True, text=True, timeout=30)

    def run_compare(self, mode="flag", expect_sha=None, out=None):
        self.counter += 1
        out = out or self.root / f"metrics-{self.counter}.log"
        argv = self.make_argv(out, mode=mode, expect_sha=expect_sha)
        return self.run_argv(argv), out, argv

    def assert_invalid(self, proc, out):
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertFalse(out.exists(), "INPUT_INVALID created --out")
        self.assertIn("INPUT_INVALID", proc.stderr)

    def assert_usage(self, proc, out):
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse(out.exists(), "usage error created --out")

    def output(self, path):
        raw = path.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertNotIn(b"\r", raw)
        lines = raw.decode("utf-8").splitlines()
        pairs = [line.split("=", 1) for line in lines]
        self.assertTrue(all(len(pair) == 2 for pair in pairs))
        keys = [pair[0] for pair in pairs]
        self.assertEqual(keys, EXPECTED_KEYS)
        return keys, dict(pairs), raw

    def mutate_candidate(self, function):
        self.candidate_log.write_bytes(function(self.candidate_log.read_bytes()))

    def test_pass_deterministic_provenance_and_no_leakage(self):
        proc, out, argv = self.run_compare()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _keys, values, first = self.output(out)
        self.assertEqual(values["verdict"], "GATE_PASS")
        self.assertEqual(values["violations"], "none")
        self.assertEqual(values["flags"], "none")
        self.assertEqual(values["n_cp_cp"], "396")
        self.assertEqual(values["n_mate_mate"], "0")
        self.assertEqual(values["mean_signed"], "0.000000")
        self.assertEqual(values["mean_abs"], "0.000000")
        self.assertEqual(values["nps_regression"], "0.000000")
        self.assertEqual(values["comparator_sha256"], sha(COMPARATOR.read_bytes()))
        self.assertEqual(values["candidate_log_sha256"], sha(self.candidate_log.read_bytes()))
        self.assertEqual(values["reference_log_sha256"], sha(self.reference_log.read_bytes()))
        self.assertEqual(values["suite_sha256"], self.suite_sha)
        self.assertEqual(values["candidate_engine_sha256"], sha(self.candidate_engine.read_bytes()))
        self.assertEqual(values["reference_engine_sha256"], sha(self.reference_engine.read_bytes()))
        self.assertEqual(json.loads(values["argv_json"]), argv[1:])
        self.assertEqual(values["depth"], "6")
        self.assertEqual(values["flip_threshold_cp"], "300")
        self.assertEqual(values["delta_count_threshold_cp"], "50")
        self.assertEqual(values["mean_signed_bar_cp"], "5")
        self.assertEqual(values["nps_bar_pct"], "3.000000")
        self.assertEqual(values["nps_mode"], "flag")
        text = first.decode("utf-8")
        self.assertNotIn("4k3/8/8", text)
        self.assertNotIn("e2e4", text)
        self.assertNotIn("worst", text.lower())
        proc2 = self.run_argv(argv)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        self.assertEqual(out.read_bytes(), first, "identical inputs+argv were not byte-identical")

    def test_strict_pass_and_nps_mode_omission_is_usage_error(self):
        proc, out, _argv = self.run_compare(mode="strict")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.output(out)[1]["nps_mode"], "strict")
        out2 = self.root / "omitted-mode.log"
        argv = self.make_argv(out2, mode="flag")
        index = argv.index("--nps-mode")
        del argv[index:index + 2]
        proc2 = self.run_argv(argv)
        self.assert_usage(proc2, out2)

    def test_every_required_argument_is_required(self):
        options = [
            "--candidate-log", "--reference-log", "--suite",
            "--expect-suite-sha256", "--candidate-engine", "--reference-engine",
            "--depth", "--flip-threshold-cp", "--delta-count-threshold-cp",
            "--mean-signed-bar-cp", "--nps-bar-pct", "--nps-mode", "--out",
        ]
        for option in options:
            with self.subTest(option=option):
                out = self.root / (option[2:] + "-omitted.log")
                argv = self.make_argv(out)
                index = argv.index(option)
                del argv[index:index + 2]
                proc = self.run_argv(argv)
                self.assert_usage(proc, out)

    def test_invalid_cli_values_and_output_collision(self):
        replacements = [
            ("--nps-mode", "bogus"), ("--depth", "0"),
            ("--flip-threshold-cp", "-1"), ("--delta-count-threshold-cp", "-1"),
            ("--mean-signed-bar-cp", "-1"), ("--nps-bar-pct", "-1"),
            ("--nps-bar-pct", "nan"), ("--expect-suite-sha256", "ABC"),
            ("--expect-suite-sha256", "0" * 63),
        ]
        for option, value in replacements:
            with self.subTest(option=option, value=value):
                out = self.root / f"invalid-{self.counter}-{len(value)}.log"
                self.counter += 1
                argv = self.make_argv(out)
                argv[argv.index(option) + 1] = value
                proc = self.run_argv(argv)
                self.assert_usage(proc, out)
        original = self.candidate_log.read_bytes()
        argv = self.make_argv(self.candidate_log)
        proc = self.run_argv(argv)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.candidate_log.read_bytes(), original)

    def test_nps_flag_vs_strict_and_ratio_of_sums_primary(self):
        self.candidate_rows[0]["nodes"] = "1"
        self.candidate_rows[0]["wall"] = "1.000000"
        self.write_inputs()
        proc_flag, out_flag, _ = self.run_compare(mode="flag")
        self.assertEqual(proc_flag.returncode, 0, proc_flag.stderr)
        values = self.output(out_flag)[1]
        self.assertEqual(values["verdict"], "GATE_PASS")
        self.assertEqual(values["flags"], "nps_regression_gt_bar_flag")
        self.assertEqual(values["violations"], "none")
        expected_cand = (1 + 395 * 100) / (1.0 + 395 * 0.001)
        expected_ref = 100 / 0.001
        expected_regression = (expected_ref - expected_cand) / expected_ref
        self.assertEqual(values["nps_candidate"], format(expected_cand, ".6f"))
        self.assertEqual(values["nps_reference"], format(expected_ref, ".6f"))
        self.assertEqual(values["nps_regression"], format(expected_regression, ".6f"))
        row_mean_regression = (expected_ref - ((1.0 + 395 * 100000.0) / 396)) / expected_ref
        self.assertLess(row_mean_regression, 0.03)
        self.assertGreater(expected_regression, 0.03)
        self.assertEqual(values["nps_candidate_row_min"], "1.000000")
        self.assertEqual(values["nps_candidate_row_max"], "100000.000000")
        self.assertEqual(values["nps_candidate_row_mean"],
                         format((1.0 + 395 * 100000.0) / 396, ".6f"))
        self.assertEqual(values["nps_reference_row_min"], "100000.000000")
        self.assertEqual(values["nps_reference_row_mean"], "100000.000000")
        self.assertEqual(values["nps_reference_row_max"], "100000.000000")
        proc_strict, out_strict, _ = self.run_compare(mode="strict")
        self.assertEqual(proc_strict.returncode, 1, proc_strict.stderr)
        strict = self.output(out_strict)[1]
        self.assertEqual(strict["verdict"], "GATE_FAIL")
        self.assertIn("nps_regression_gt_bar", strict["violations"])
        self.assertEqual(strict["flags"], "none")

    def test_nps_threshold_is_inclusive(self):
        for nodes, expected_code in ((97, 0), (96, 1)):
            with self.subTest(nodes=nodes):
                self.reset_case()
                for item in self.reference_rows:
                    item["wall"] = "1.000000"
                for item in self.candidate_rows:
                    item["wall"] = "1.000000"
                    item["nodes"] = str(nodes)
                self.write_inputs()
                proc, out, _ = self.run_compare(mode="strict")
                self.assertEqual(proc.returncode, expected_code, proc.stderr)
                values = self.output(out)[1]
                self.assertEqual(values["nps_regression"], format((100 - nodes) / 100, ".6f"))

    def test_mean_signed_bar_inclusive_and_signed_failures(self):
        for score, expected_code, expected_mean in ((105, 0, "5.000000"),
                                                   (106, 1, "6.000000"),
                                                   (94, 1, "-6.000000")):
            with self.subTest(score=score):
                self.reset_case()
                for item in self.candidate_rows:
                    item["score"] = str(score)
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assertEqual(proc.returncode, expected_code, proc.stderr)
                values = self.output(out)[1]
                self.assertEqual(values["mean_signed"], expected_mean)
                self.assertEqual(values["mean_abs"], expected_mean.lstrip("-"))

    def test_delta_count_and_mean_abs_are_report_only(self):
        self.candidate_rows[0]["score"] = "151"
        self.candidate_rows[1]["score"] = "49"
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["verdict"], "GATE_PASS")
        self.assertEqual(values["mean_signed"], "0.000000")
        self.assertEqual(values["mean_abs"], format(102 / 396, ".6f"))
        self.assertEqual(values["n_delta_gt_50"], "2")
        self.assertEqual(values["violations"], "none")

    def test_flip_threshold_inclusive_and_below_threshold_report(self):
        for ref_score, expected_code, eligible, flips, below in (
                (300, 1, "1", "1", "0"),
                (-300, 1, "1", "1", "0"),
                (299, 0, "0", "0", "1")):
            with self.subTest(ref_score=ref_score):
                self.reset_case()
                self.reference_rows[0]["score"] = str(ref_score)
                self.candidate_rows[0]["score"] = str(ref_score)
                self.candidate_rows[0]["bestmove"] = "e7e5"
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assertEqual(proc.returncode, expected_code, proc.stderr)
                values = self.output(out)[1]
                self.assertEqual(values["n_flip_eligible"], eligible)
                self.assertEqual(values["n_flip"], flips)
                self.assertEqual(values["n_bestmove_diff_below_threshold"], below)

    def test_mate_depth_difference_is_report_only(self):
        for index, depth in enumerate((1, 2, 3, 6)):
            self.candidate_rows[index] = row(kind="mate", score=3, depth=depth)
            self.reference_rows[index] = row(kind="mate", score=3, depth=6)
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["n_cp_cp"], "392")
        self.assertEqual(values["n_mate_mate"], "4")
        self.assertEqual(values["n_mate_mate_ok"], "4")
        self.assertEqual(values["n_mate_depth_diff"], "3")
        self.assertEqual(values["violations"], "none")

    def test_mate_score_and_bestmove_mismatches_are_strict(self):
        cases = [
            (row(kind="mate", score=4), row(kind="mate", score=3), "1", "0"),
            (row(kind="mate", score=3, bestmove="e7e5"), row(kind="mate", score=3), "0", "1"),
            (row(kind="mate", score=4, bestmove="e7e5"), row(kind="mate", score=3), "1", "1"),
        ]
        for cand, ref, score_bad, move_bad in cases:
            with self.subTest(score_bad=score_bad, move_bad=move_bad):
                self.reset_case()
                self.candidate_rows[0] = cand
                self.reference_rows[0] = ref
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assertEqual(proc.returncode, 1, proc.stderr)
                values = self.output(out)[1]
                self.assertEqual(values["n_mate_mate_score_mismatch"], score_bad)
                self.assertEqual(values["n_mate_mate_bestmove_mismatch"], move_bad)
                self.assertEqual(values["n_mate_mate_ok"], "0")
                self.assertEqual(values["mean_signed"], "0.000000")

    def test_all_396_class_partition_and_kind_mismatches(self):
        for index in range(390, 392):
            self.candidate_rows[index] = row(kind="mate", score=3)
            self.reference_rows[index] = row(kind="mate", score=3)
        for index in range(392, 394):
            self.candidate_rows[index] = row(kind="mate", score=3)
            self.reference_rows[index] = row(kind="cp", score=100)
        for index in range(394, 396):
            self.candidate_rows[index] = row(kind="cp", score=100)
            self.reference_rows[index] = row(kind="mate", score=3)
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["n_cp_cp"], "390")
        self.assertEqual(values["n_mate_mate"], "2")
        self.assertEqual(values["n_mate_cp"], "2")
        self.assertEqual(values["n_cp_mate"], "2")
        self.assertEqual(sum(int(values[key]) for key in
                             ("n_cp_cp", "n_mate_mate", "n_mate_cp", "n_cp_mate")), 396)
        self.assertIn("n_mate_cp", values["violations"])
        self.assertIn("n_cp_mate", values["violations"])

    def test_mate_scores_never_enter_cp_means(self):
        self.candidate_rows[0] = row(kind="mate", score=999)
        self.reference_rows[0] = row(kind="mate", score=1)
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["n_cp_cp"], "395")
        self.assertEqual(values["mean_signed"], "0.000000")
        self.assertEqual(values["mean_abs"], "0.000000")
        self.assertEqual(values["n_delta_gt_50"], "0")
        self.assertEqual(values["n_mate_mate_score_mismatch"], "1")

    def test_zero_cp_cp_fails_closed_with_honest_metrics(self):
        self.candidate_rows = [row(kind="mate", score=3) for _ in range(N)]
        self.reference_rows = [row(kind="mate", score=3) for _ in range(N)]
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["n_cp_cp"], "0")
        self.assertEqual(values["n_mate_mate"], "396")
        self.assertEqual(values["mean_signed"], "nan")
        self.assertEqual(values["mean_abs"], "nan")
        self.assertEqual(values["nps_cp_cp_regression"], "nan")
        self.assertIn("mean_signed_undefined", values["violations"])
        self.assertNotEqual(values["nps_regression"], "nan")

    def test_cp_cp_only_nps_is_secondary_to_all_row_primary(self):
        for index in range(390, 396):
            self.candidate_rows[index] = row(kind="mate", score=3, wall=10.0)
            self.reference_rows[index] = row(kind="mate", score=3, wall=0.001)
        self.write_inputs()
        proc, out, _ = self.run_compare(mode="flag")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        values = self.output(out)[1]
        self.assertGreater(float(values["nps_regression"]), 0.03)
        self.assertEqual(values["nps_cp_cp_regression"], "0.000000")
        self.assertEqual(values["flags"], "nps_regression_gt_bar_flag")

    def test_header_line_count_and_lf_validation(self):
        mutations = [
            lambda b: b.replace(HEADER.encode(), b"wrong\theader", 1),
            lambda b: b[:-1],
            lambda b: b + b"\n",
            lambda b: b.replace(b"\n", b"\r\n"),
            lambda b: b.replace(b"\n", b"\n\n", 1),
            lambda b: b"\n".join(b.split(b"\n")[:2] + b.split(b"\n")[3:]),
            lambda b: b.replace(b"# G1-D6-COMPLETE", b"# EXTRA\n# G1-D6-COMPLETE", 1),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                self.reset_case()
                self.mutate_candidate(mutate)
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_fen_order_and_field_count_validation(self):
        def swap_first_rows(data):
            lines = data.split(b"\n")
            lines[1], lines[2] = lines[2], lines[1]
            return b"\n".join(lines)

        mutations = [
            swap_first_rows,
            lambda b: b.replace(b"4k3/8/8/8/8/8/8/4K3", b"8/8/8/8/8/8/8/8", 1),
            lambda b: b.replace(b"\te2e4\t", b"\t", 1),
            lambda b: b.replace(b"\te2e4\t", b"\te2e4\textra\t", 1),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                self.reset_case()
                self.mutate_candidate(mutate)
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_sentinel_validation(self):
        mutations = [
            lambda b: b.replace(b"# G1-D6-COMPLETE", b"# NOT-COMPLETE", 1),
            lambda b: b.replace(b"rows=396", b"rows=395", 1),
            lambda b: b.replace(self.suite_sha.encode(), b"0" * 64, 1),
            lambda b: b.replace(sha(self.candidate_engine.read_bytes()).encode(), b"0" * 64, 1),
            lambda b: b.replace(b"depth=6", b"depth=5", 1),
            lambda b: b + b"extra\n",
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                self.reset_case()
                self.mutate_candidate(mutate)
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_suite_sha_count_and_engine_distinctness_validation(self):
        proc, out, _ = self.run_compare(expect_sha="0" * 64)
        self.assert_invalid(proc, out)
        self.reset_case()
        self.suite_path.write_bytes(("\n".join(self.suite_lines[:-1]) + "\n").encode())
        self.suite_sha = sha(self.suite_path.read_bytes())
        proc, out, _ = self.run_compare()
        self.assert_invalid(proc, out)
        self.reset_case()
        self.reference_engine.write_bytes(self.candidate_engine.read_bytes())
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assert_invalid(proc, out)

    def test_depth_protocol_validation(self):
        cases = [row(depth=5), row(depth=7), row(depth=0),
                 row(kind="mate", score=3, depth=0),
                 row(kind="mate", score=3, depth=7)]
        for index, bad in enumerate(cases):
            with self.subTest(index=index):
                self.reset_case()
                self.candidate_rows[0] = bad
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_score_kind_score_and_bestmove_validation(self):
        cases = [
            row(kind="CP"), row(score="1.5"), row(kind="mate", score=0),
            row(bestmove="0000"), row(bestmove="E2E4"), row(bestmove="e2e9"),
            row(score="9" * 5000),
        ]
        for index, bad in enumerate(cases):
            with self.subTest(index=index):
                self.reset_case()
                self.candidate_rows[0] = bad
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_nodes_and_wall_validation(self):
        cases = [
            row(nodes=0), row(nodes=-1), row(nodes="1.5"),
            row(wall=0), row(wall=-0.1), row(wall="nan"),
            row(wall="inf"), row(wall="abc"),
        ]
        for index, bad in enumerate(cases):
            with self.subTest(index=index):
                self.reset_case()
                self.candidate_rows[0] = bad
                self.write_inputs()
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_invalid_preserves_existing_out_and_sanitizes_error(self):
        out = self.root / "existing.log"
        out.write_bytes(b"KEEP\n")
        self.candidate_rows[0]["nodes"] = "0"
        self.write_inputs()
        proc, returned_out, _ = self.run_compare(out=out)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(returned_out, out)
        self.assertEqual(out.read_bytes(), b"KEEP\n")
        self.assertNotIn("4k3/8/8", proc.stderr)

    def test_gate_fail_evaluates_all_bars_and_emits_aggregate_only(self):
        for index in range(N):
            self.candidate_rows[index]["score"] = str(int(self.reference_rows[index]["score"]) + 6)
        self.reference_rows[0]["score"] = "300"
        self.candidate_rows[0]["score"] = "306"
        self.candidate_rows[0]["bestmove"] = "e7e5"
        self.candidate_rows[1] = row(kind="mate", score=4)
        self.reference_rows[1] = row(kind="mate", score=3)
        self.candidate_rows[2] = row(kind="mate", score=3)
        self.reference_rows[2] = row(kind="cp", score=100)
        self.candidate_rows[3]["wall"] = "1.000000"
        self.write_inputs()
        proc, out, _ = self.run_compare(mode="strict")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        _keys, values, raw = self.output(out)
        for violation in ("n_flip", "n_mate_mate_score_mismatch", "n_mate_cp",
                          "mean_signed_abs_gt_bar", "nps_regression_gt_bar"):
            self.assertIn(violation, values["violations"])
        self.assertEqual(values["verdict"], "GATE_FAIL")
        text = raw.decode("utf-8")
        self.assertNotIn("4k3/8/8", text)
        self.assertNotIn("e2e4", text)
        self.assertNotIn("e7e5", text)
        self.assertNotIn("worst", text.lower())

    def test_delta_count_threshold_is_strictly_greater(self):
        for index, score in enumerate((150, 151, 50, 49)):
            self.candidate_rows[index]["score"] = str(score)
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["n_delta_gt_50"], "2")  # only +51 and -51
        self.assertEqual(values["mean_signed"], "0.000000")
        self.assertEqual(values["mean_abs"], format(202 / 396, ".6f"))

    def test_flag_mode_does_not_mask_other_violations(self):
        for item in self.candidate_rows:
            item["score"] = "106"
        self.candidate_rows[0]["wall"] = "1.000000"
        self.write_inputs()
        proc, out, _ = self.run_compare(mode="flag")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        values = self.output(out)[1]
        self.assertEqual(values["verdict"], "GATE_FAIL")
        self.assertIn("mean_signed_abs_gt_bar", values["violations"])
        self.assertNotIn("nps_regression_gt_bar", values["violations"])
        self.assertEqual(values["flags"], "nps_regression_gt_bar_flag")

    def test_reference_log_is_validated_symmetrically(self):
        def swap_first_rows(data):
            lines = data.split(b"\n")
            lines[1], lines[2] = lines[2], lines[1]
            return b"\n".join(lines)

        mutations = [
            swap_first_rows,
            lambda b: b.replace(b"# G1-D6-COMPLETE", b"# NOT-COMPLETE", 1),
            lambda b: b.replace(sha(self.reference_engine.read_bytes()).encode(), b"0" * 64, 1),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                self.reset_case()
                self.reference_log.write_bytes(mutate(self.reference_log.read_bytes()))
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)

    def test_extreme_numeric_inputs_fail_closed(self):
        mutations = [
            lambda b: b.replace(b"rows=396", b"rows=" + b"9" * 5000, 1),
            lambda b: b.replace(b"depth=6", b"depth=" + b"9" * 5000, 1),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(sentinel=index):
                self.reset_case()
                self.mutate_candidate(mutate)
                proc, out, _ = self.run_compare()
                self.assert_invalid(proc, out)
        self.reset_case()
        self.candidate_rows[0]["score"] = "9" * 4000
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assert_invalid(proc, out)
        self.reset_case()
        for item in self.candidate_rows:
            item["wall"] = "1e308"
        self.write_inputs()
        proc, out, _ = self.run_compare()
        self.assert_invalid(proc, out)

    def test_missing_inputs_exit3_and_output_write_error_exit2(self):
        self.candidate_log.unlink()
        proc, out, _ = self.run_compare()
        self.assert_invalid(proc, out)
        self.reset_case()
        out = self.root / "missing-directory" / "metrics.log"
        proc, out, _ = self.run_compare(out=out)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
