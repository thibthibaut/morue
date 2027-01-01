"""Synthetic-only stdlib tests for tools/sample_fresh_holdout.py.

No test reads ~/data, the production panel_exclusions.fen, or any engine binary.
All input, exclusion, and output files live in temporary directories.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import sample_fresh_holdout as sampler  # noqa: E402


FEN_A = "8/8/8/8/8/8/4K3/4k3 w - - 0 1"
FEN_B = "8/8/8/8/8/8/4K3/4k3 b - - 0 1"
FEN_C = "8/8/8/8/8/8/4K3/4k3 w KQ - 0 1"
FEN_D = "8/8/8/8/8/8/4K3/4k3 b KQ - 0 1"
FEN_E = "8/8/8/8/8/8/4K3/4k3 w - e3 0 1"
FEN_F = "8/8/8/8/8/8/4K3/4k3 b - e3 0 1"
FEN_G = "8/8/8/8/8/8/4K3/4k3 w KQ e3 0 1"
FEN_H = "8/8/8/8/8/8/4K3/4k3 b KQ e3 0 1"


def four(field: str) -> str:
    return " ".join(field.split()[:4])


def cp_eval(depth: int, cp: int, **extra: object) -> dict[str, object]:
    pv: dict[str, object] = {"cp": cp, "line": "e2e4"}
    pv.update(extra)
    return {"depth": depth, "pvs": [pv], "knodes": 1}


def mate_eval(depth: int, mate: int = 3) -> dict[str, object]:
    return {"depth": depth, "pvs": [{"mate": mate, "line": "e2e4"}], "knodes": 1}


def record(fen: str, *evals: dict[str, object]) -> str:
    return json.dumps({"fen": fen, "evals": list(evals)})


class FreshHoldoutTests(unittest.TestCase):
    def test_four_field_normalization(self) -> None:
        self.assertEqual(sampler.normalize_fen(FEN_A), four(FEN_A))
        self.assertEqual(
            sampler.normalize_fen("  8/8/8/8/8/8/4K3/4k3   w   -   -  99  120  "),
            "8/8/8/8/8/8/4K3/4k3 w - -",
        )
        self.assertEqual(sampler.normalize_fen(FEN_A), sampler.normalize_fen(FEN_A.replace(" 0 1", " 77 42")))
        with self.assertRaises(ValueError):
            sampler.normalize_fen("8/8/8 w -")

    def test_label_depth_and_tie_filtering(self) -> None:
        # The deepest qualifying primary cp PV wins, not the first or shallowest.
        chosen = {
            "evals": [
                cp_eval(29, 9000),
                cp_eval(30, 100),
                cp_eval(35, -250),
                cp_eval(31, 999),
            ]
        }
        self.assertEqual(sampler.extract_label(chosen), (35, -250))
        self.assertEqual(
            sampler.extract_label({"evals": [cp_eval(35, 100), cp_eval(35, 200)]}),
            (35, 100),
        )
        self.assertEqual(sampler.extract_label({"evals": [cp_eval(30, 2000)]}), (30, 2000))
        self.assertEqual(sampler.extract_label({"evals": [cp_eval(30, -2000)]}), (30, -2000))
        self.assertIsNone(sampler.extract_label({"evals": [cp_eval(29, 10)]}))

        # Secondary PVs are not alternative labels to shop through.
        secondary = {
            "evals": [
                {
                    "depth": 40,
                    "pvs": [{"mate": 2}, {"cp": 10}],
                }
            ]
        }
        self.assertIsNone(sampler.extract_label(secondary))

    def test_label_deep_invalid_falls_back(self) -> None:
        # Filtering happens per entry before deepest selection.  A deep
        # out-of-range cp or mate-only entry cannot erase a shallower valid cp.
        for deep_invalid in (cp_eval(40, 2001), cp_eval(40, -2001), mate_eval(40)):
            with self.subTest(deep_invalid=deep_invalid):
                self.assertEqual(
                    sampler.extract_label(
                        {"evals": [cp_eval(30, 100), deep_invalid]}
                    ),
                    (30, 100),
                )
        self.assertIsNone(
            sampler.extract_label({"evals": [cp_eval(29, 100), cp_eval(40, 2001)]})
        )

    def test_label_cp_and_mate_coexistence(self) -> None:
        # Canonical pick_label does not reject a valid cp merely because the
        # same PV also has a mate key; the valid deep cp still wins.
        self.assertEqual(
            sampler.extract_label(
                {"evals": [cp_eval(30, 100), cp_eval(40, 250, mate=2)]}
            ),
            (40, 250),
        )
        self.assertIsNone(sampler.extract_label({"evals": [mate_eval(40)]}))

    def test_production_exclusion_default_and_audit_arguments(self) -> None:
        args = sampler.build_parser().parse_args([])
        self.assertEqual(args.exclusions, "~/data/panel_exclusions.fen")
        self.assertIsNone(args.exclusions_sha256)
        self.assertIsNone(args.exclusions_count)

        args = sampler.build_parser().parse_args(
            [
                "--expected-exclusions-sha256",
                "synthetic-sha",
                "--expected-exclusions-count",
                "7",
            ]
        )
        self.assertEqual(args.exclusions_sha256, "synthetic-sha")
        self.assertEqual(args.exclusions_count, 7)

    def test_zstd_input_uses_zstd_dc(self) -> None:
        class FakeProcess:
            def __init__(self) -> None:
                self.stdout = io.StringIO(record(FEN_A, cp_eval(30, 100)) + "\n")
                self.returncode = 0

            def wait(self) -> int:
                return self.returncode

            def poll(self) -> int:
                return self.returncode

            def kill(self) -> None:
                self.returncode = -9

        process = FakeProcess()
        with mock.patch.object(sampler.subprocess, "Popen", return_value=process) as popen:
            with sampler.open_input(Path("synthetic.zst")) as lines:
                self.assertEqual(len(list(lines)), 1)
        self.assertEqual(popen.call_args.args[0], ["zstd", "-dc", "synthetic.zst"])

    def test_algorithm_r_tiny_fixture_and_exact_calls(self) -> None:
        class FakeRng:
            def __init__(self, values: list[int]) -> None:
                self.values = values
                self.bounds: list[int] = []

            def randrange(self, bound: int) -> int:
                self.bounds.append(bound)
                return self.values.pop(0)

        rng = FakeRng([0, 4])
        reservoir = sampler.AlgorithmR(3, rng=rng)
        for item in ["a", "b", "c", "d", "e"]:
            reservoir.offer(item)
        # Initial fill is a,b,c.  Row 4 replaces slot 0; row 5 draws slot 4
        # and therefore does not replace anything.
        self.assertEqual(reservoir.reservoir, ["d", "b", "c"])
        self.assertEqual(rng.bounds, [4, 5])
        self.assertEqual(reservoir.randrange_calls, 2)
        self.assertEqual(reservoir.finish(), ["d", "b", "c"])

        first = sampler.reservoir_sample(list(range(9)), 4, seed=sampler.SEED)
        second = sampler.reservoir_sample(list(range(9)), 4, seed=sampler.SEED)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 4)

    def test_pre_dedup_precedes_reservoir_and_exclusions(self) -> None:
        lines = [
            record(FEN_A, cp_eval(30, 100)),
            # Same four-field key, different clocks and label: duplicate.
            record(FEN_A.replace(" 0 1", " 99 80"), cp_eval(40, 999)),
            record(FEN_B, cp_eval(30, 200)),  # public exclusion
            record(FEN_C, cp_eval(30, 300)),  # old sealed exclusion
            record(FEN_D, cp_eval(30, 400)),
            record(FEN_E, cp_eval(30, 500)),
            record(FEN_F, cp_eval(29, 600)),  # not qualified
            record(FEN_G, cp_eval(30, 2001)),  # not qualified
        ]
        excluded = {four(FEN_B), four(FEN_C)}
        reservoir, counts = sampler.sample_records(lines, n=3, exclusion_keys=excluded)
        self.assertEqual(counts["input_rows"], 8)
        self.assertEqual(counts["qualified_rows"], 6)
        self.assertEqual(counts["unique_qualified_rows"], 5)
        self.assertEqual(counts["duplicate_count"], 1)
        self.assertEqual(counts["exclusion_count"], 2)
        self.assertEqual(counts["eligible_rows"], 3)
        self.assertEqual(counts["final_n"], 3)
        self.assertEqual(counts["randrange_calls"], 0)
        by_key = {item.fen: item for item in reservoir}
        self.assertEqual(set(by_key), {four(FEN_A), four(FEN_D), four(FEN_E)})
        # The first qualified occurrence supplies the label before dedup.
        self.assertEqual(by_key[four(FEN_A)].cp, 100)
        self.assertTrue(all(item.depth >= 30 for item in reservoir))

    def test_cli_deterministic_output_and_zero_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "synthetic.jsonl"
            public_path = root / "public.fen"
            old_path = root / "old.tsv"
            output_one = root / "one.tsv"
            output_two = root / "two.tsv"
            lines = [
                record(FEN_A, cp_eval(30, 100)),
                record(FEN_B, cp_eval(30, 200)),
                record(FEN_C, cp_eval(30, 300)),
                record(FEN_D, cp_eval(30, 400)),
                record(FEN_E, cp_eval(30, 500)),
                record(FEN_F, cp_eval(30, 600)),
                record(FEN_G, cp_eval(30, 700)),
                record(FEN_H, cp_eval(30, 800)),
                record(FEN_A.replace(" 0 1", " 12 34"), cp_eval(30, 999)),
            ]
            input_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            # Both exclusion sources use different FEN clock fields to prove
            # that keys, rather than raw rows, are compared.
            public_path.write_text(FEN_B.replace(" 0 1", " 88 77") + "\n", encoding="utf-8")
            public_sha256 = hashlib.sha256(public_path.read_bytes()).hexdigest()
            old_path.write_text("fen\tcp\n" + four(FEN_C) + "\t-999\n", encoding="utf-8")

            outputs = []
            metadata = []
            for output in (output_one, output_two):
                command = [
                    sys.executable,
                    str(ROOT / "tools" / "sample_fresh_holdout.py"),
                    "--input",
                    str(input_path),
                    "--input-format",
                    "plain",
                    "--output",
                    str(output),
                    "--exclusions",
                    str(public_path),
                    "--exclusions-sha256",
                    public_sha256,
                    "--exclusions-count",
                    "1",
                    "--old-heldout",
                    str(old_path),
                    "--n",
                    "4",
                    "--progress-interval",
                    "0",
                ]
                result = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                outputs.append(output.read_bytes())
                metadata.append(json.loads(result.stdout))
                # Progress and metadata must not disclose any source row.
                for fen in (FEN_A, FEN_B, FEN_C, FEN_D, FEN_E, FEN_F, FEN_G, FEN_H):
                    self.assertNotIn(fen, result.stdout)
                    self.assertNotIn(fen, result.stderr)
                    self.assertNotIn(four(fen), result.stdout)
                    self.assertNotIn(four(fen), result.stderr)

            self.assertEqual(outputs[0], outputs[1])
            digest = hashlib.sha256(outputs[0]).hexdigest()
            self.assertEqual(metadata[0]["output_sha256"], digest)
            self.assertEqual(metadata[1]["output_sha256"], digest)
            self.assertEqual(
                (root / "one.tsv.sha256").read_text(encoding="utf-8"),
                f"{digest}  one.tsv\n",
            )
            for item in metadata:
                self.assertEqual(item["seed"], 20_270_101)
                self.assertEqual(item["requested_n"], 4)
                self.assertEqual(item["final_n"], 4)
                self.assertEqual(item["verification_overlap"], 0)
                self.assertEqual(item["verification_overlap_public"], 0)
                self.assertEqual(item["verification_overlap_old"], 0)
                self.assertEqual(item["duplicate_count"], 1)
                self.assertEqual(item["exclusion_count"], 2)
                self.assertEqual(item["eligible_rows"], 6)
                self.assertEqual(item["randrange_calls"], 2)
                self.assertEqual(item["expected_public_exclusions_sha256"], public_sha256)
                self.assertEqual(item["expected_public_exclusion_count"], 1)
                self.assertTrue(item["public_exclusions_sha256_verified"])
                self.assertTrue(item["public_exclusion_count_verified"])

            output_keys = []
            for line in outputs[0].decode("utf-8").splitlines():
                fen, cp = line.split("\t")
                self.assertEqual(len(fen.split()), 4)
                self.assertLessEqual(abs(int(cp)), 2000)
                output_keys.append(fen)
            self.assertEqual(len(output_keys), len(set(output_keys)))
            self.assertTrue(set(output_keys).isdisjoint({four(FEN_B), four(FEN_C)}))

    def test_verification_rejects_overlap_without_echoing_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic-output.tsv"
            path.write_text(four(FEN_A) + "\t10\n", encoding="utf-8")
            with self.assertRaises(sampler.ProtocolError) as raised:
                sampler.verify_output(
                    path,
                    public_keys={four(FEN_A)},
                    old_keys=set(),
                    expected_n=1,
                )
            self.assertNotIn(FEN_A, str(raised.exception))
            self.assertNotIn(four(FEN_A), str(raised.exception))


class ProductionGuardTests(unittest.TestCase):
    """Dynamic guard tests with every production default redirected to temp files."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.input_path = self.root / "input.jsonl"
        self.public_path = self.root / "panel_exclusions.fen"
        self.old_path = self.root / "sample_heldout.tsv"
        self.production_output = self.root / "fresh_holdout_232k.tsv"
        self.production_sha = Path(str(self.production_output) + ".sha256")
        self.production_metadata = Path(str(self.production_output) + ".meta.json")
        self.custom_output = self.root / "custom.tsv"

        self.input_path.write_text(record(FEN_C, cp_eval(30, 100)) + "\n", encoding="utf-8")
        self.public_path.write_text(four(FEN_A) + "\n", encoding="utf-8")
        self.old_path.write_text("fen\tcp\n" + four(FEN_B) + "\t0\n", encoding="utf-8")
        self.public_sha256 = hashlib.sha256(self.public_path.read_bytes()).hexdigest()

        # No test in this class can fall back to a real production path.
        for name, value in (
            ("DEFAULT_OUTPUT", str(self.production_output)),
            ("DEFAULT_PUBLIC_EXCLUSIONS", str(self.public_path)),
            ("DEFAULT_OLD_HELDOUT", str(self.old_path)),
        ):
            patcher = mock.patch.object(sampler, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def arguments(self, **overrides: object) -> list[str]:
        options: dict[str, object] = {
            "input": str(self.input_path),
            "output": str(self.production_output),
            "exclusions": str(self.public_path),
            "old_heldout": str(self.old_path),
            "exclusions_sha256": self.public_sha256,
            "exclusions_count": "1",
            "metadata": None,
            "sha256": None,
            "n": None,
            "force": False,
        }
        options.update(overrides)
        args = [
            "--input",
            str(options["input"]),
            "--input-format",
            "plain",
            "--output",
            str(options["output"]),
            "--progress-interval",
            "0",
        ]
        for flag, key in (
            ("--exclusions", "exclusions"),
            ("--old-heldout", "old_heldout"),
            ("--exclusions-sha256", "exclusions_sha256"),
            ("--exclusions-count", "exclusions_count"),
            ("--metadata", "metadata"),
            ("--sha256", "sha256"),
            ("--n", "n"),
        ):
            value = options[key]
            if value is not None:
                args.extend((flag, str(value)))
        if options["force"]:
            args.append("--force")
        return args

    def invoke(self, args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.object(sampler.sys, "stdout", stdout),
            mock.patch.object(sampler.sys, "stderr", stderr),
        ):
            code = sampler.main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def assert_production_absent(self) -> None:
        for path in (self.production_output, self.production_sha, self.production_metadata):
            self.assertFalse(path.exists(), str(path))

    def assert_rejected(self, args: list[str], message: str) -> str:
        code, stdout, stderr = self.invoke(args)
        self.assertEqual(code, 2, stderr)
        self.assertEqual(stdout, "")
        self.assertIn(message, stderr)
        return stderr

    def test_missing_expected_sha_or_count(self) -> None:
        cases = (
            ("both", {"exclusions_sha256": None, "exclusions_count": None}),
            ("sha", {"exclusions_sha256": None}),
            ("count", {"exclusions_count": None}),
        )
        for name, overrides in cases:
            with self.subTest(name=name):
                self.assert_rejected(
                    self.arguments(**overrides),
                    "requires explicit expected exclusion SHA/count",
                )
                self.assert_production_absent()

    def test_sha_mismatch(self) -> None:
        self.assert_rejected(
            self.arguments(exclusions_sha256="0" * 64),
            "public exclusion SHA-256 mismatch",
        )
        self.assert_production_absent()

    def test_count_mismatch(self) -> None:
        self.assert_rejected(
            self.arguments(exclusions_count="2"),
            "public exclusion key count mismatch",
        )
        self.assert_production_absent()

    def test_empty_custom_and_mistyped_public_exclusions(self) -> None:
        custom = self.root / "custom.fen"
        custom.write_bytes(self.public_path.read_bytes())
        cases = (
            ("empty", ""),
            ("custom", str(custom)),
            ("mistyped", str(self.root / "panel_exclusions.typo")),
        )
        for name, path in cases:
            with self.subTest(name=name):
                self.assert_rejected(
                    self.arguments(exclusions=path),
                    "exact default public exclusions path",
                )
                self.assert_production_absent()

    def test_old_heldout_path_is_exact(self) -> None:
        custom = self.root / "custom-old.tsv"
        custom.write_bytes(self.old_path.read_bytes())
        cases = (
            ("empty", ""),
            ("custom", str(custom)),
            ("mistyped", str(self.root / "missing.tsv")),
        )
        for name, path in cases:
            with self.subTest(name=name):
                self.assert_rejected(
                    self.arguments(old_heldout=path),
                    "exact default old heldout path",
                )
                self.assert_production_absent()

    def test_old_heldout_file_must_be_present(self) -> None:
        self.old_path.unlink()
        self.assert_rejected(
            self.arguments(),
            "production old heldout is missing",
        )
        self.assert_production_absent()

    def test_force_is_refused_at_production_destination(self) -> None:
        self.assert_rejected(
            self.arguments(force=True),
            "--force is refused for production destinations",
        )
        self.assert_production_absent()

    def test_n_must_be_exact_at_production_destination(self) -> None:
        self.assert_rejected(
            self.arguments(n=4),
            "production destination requires n=232000",
        )
        self.assert_production_absent()

    def test_verified_production_config_reaches_insufficient_rows(self) -> None:
        stderr = self.assert_rejected(
            self.arguments(),
            "insufficient eligible rows: requested 232000, got 1",
        )
        # Reaching this error proves the exact-path, presence, SHA, count, and
        # nonempty-set checks all passed before the synthetic scan.
        self.assertIn("public_keys=1", stderr)
        self.assertIn("old_keys=1", stderr)
        self.assert_production_absent()

    def test_empty_public_set_cannot_verify_into_production(self) -> None:
        self.public_path.write_bytes(b"")
        empty_sha = hashlib.sha256(b"").hexdigest()
        self.assert_rejected(
            self.arguments(exclusions_sha256=empty_sha, exclusions_count="0"),
            "production exclusion sets must be nonempty",
        )
        self.assert_production_absent()

    def test_empty_old_set_cannot_verify_into_production(self) -> None:
        self.old_path.write_text("fen\tcp\n", encoding="utf-8")
        self.assert_rejected(
            self.arguments(),
            "production exclusion sets must be nonempty",
        )
        self.assert_production_absent()

    def test_destination_exists_is_refused_and_preserved(self) -> None:
        sentinel = b"synthetic-existing-output\n"
        self.production_output.write_bytes(sentinel)
        self.assert_rejected(self.arguments(), "destination already exists")
        self.assertEqual(self.production_output.read_bytes(), sentinel)
        self.assertFalse(self.production_sha.exists())
        self.assertFalse(self.production_metadata.exists())

    def test_protected_path_is_refused(self) -> None:
        old_bytes = self.old_path.read_bytes()
        self.assert_rejected(
            self.arguments(metadata=str(self.old_path)),
            "every destination must differ from every input and exclusion path",
        )
        self.assertEqual(self.old_path.read_bytes(), old_bytes)
        self.assertFalse(self.production_output.exists())
        self.assertFalse(self.production_sha.exists())

    def test_sidecar_distinctness(self) -> None:
        shared = self.root / "shared-output"
        cases = (
            {"output": str(self.custom_output), "metadata": str(self.custom_output)},
            {"output": str(self.custom_output), "sha256": str(self.custom_output)},
            {
                "output": str(self.custom_output),
                "metadata": str(shared),
                "sha256": str(shared),
            },
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                self.assert_rejected(
                    self.arguments(**overrides),
                    "destinations must be distinct",
                )
                self.assertFalse(self.custom_output.exists())
                self.assertFalse(shared.exists())

    def test_production_guard_covers_sidecars_and_resolved_aliases(self) -> None:
        alias = self.root / "subdir" / ".." / self.production_output.name
        cases = (
            {
                "output": str(self.custom_output),
                "metadata": str(self.production_metadata),
                "exclusions": "",
            },
            {
                "output": str(self.custom_output),
                "sha256": str(self.production_sha),
                "exclusions": "",
            },
            {"output": str(self.production_sha), "exclusions": ""},
            {"output": str(alias), "exclusions": ""},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                self.assert_rejected(
                    self.arguments(**overrides),
                    "exact default public exclusions path",
                )
                self.assert_production_absent()
                self.assertFalse(self.custom_output.exists())

    def test_custom_output_remains_flexible(self) -> None:
        empty_public = self.root / "empty-public.fen"
        empty_old = self.root / "empty-old.tsv"
        empty_public.write_bytes(b"")
        empty_old.write_bytes(b"")
        code, stdout, stderr = self.invoke(
            self.arguments(
                output=str(self.custom_output),
                exclusions=str(empty_public),
                old_heldout=str(empty_old),
                exclusions_sha256=None,
                exclusions_count=None,
                n=1,
            )
        )
        self.assertEqual(code, 0, stderr)
        metadata = json.loads(stdout)
        self.assertFalse(metadata["production_destination_guard"])
        self.assertFalse(metadata["public_exclusions_sha256_verified"])
        self.assertFalse(metadata["public_exclusion_count_verified"])
        self.assertEqual(metadata["verification_overlap"], 0)
        self.assertEqual(metadata["final_n"], 1)
        self.assertTrue(self.custom_output.exists())
        self.assert_production_absent()


if __name__ == "__main__":
    unittest.main()
